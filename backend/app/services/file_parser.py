import csv
import hashlib
import io
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import PurePath
from typing import Any

from openpyxl import load_workbook

ALLOWED_EXTENSIONS = frozenset({"csv", "xlsx"})
CONTENT_TYPES = {
    "csv": "text/csv",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}

DEFAULT_COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "feedback_text": ("feedback_text", "feedback", "comment", "comments", "message", "review", "text", "body", "content"),
    "rating": ("rating", "score", "stars", "nps", "csat"),
    "external_id": ("external_id", "source_id", "ticket_id", "review_id", "id"),
    "customer_id": ("customer_id", "user_id", "account_id", "client_id"),
    "customer_name": ("customer_name", "customer", "author", "reviewer", "name", "user_name"),
    "feedback_date": ("feedback_date", "date", "submitted_at", "created_at", "timestamp"),
}


@dataclass
class ParsedFeedbackRow:
    row_number: int
    feedback_text: str
    content_hash: str
    external_id: str | None = None
    customer_id: str | None = None
    customer_name: str | None = None
    rating: Decimal | None = None
    feedback_date: datetime | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ParseResult:
    total_rows: int
    rows: list[ParsedFeedbackRow]
    errors: list[dict[str, Any]]


def sanitize_filename(filename: str) -> str:
    name = PurePath(filename or "upload").name
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "_", name).strip("._")
    return (cleaned or "upload")[:255]


def detect_file_type(filename: str, content: bytes) -> str:
    ext = PurePath(filename or "").suffix.lower().lstrip(".")
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError("Unsupported file type. Only .csv and .xlsx files are allowed.")
    if ext == "xlsx" and not content.startswith(b"PK\x03\x04"):
        raise ValueError("Invalid XLSX file content.")
    if ext == "csv" and b"\x00" in content[:4096]:
        raise ValueError("Invalid CSV file content (binary data detected).")
    return ext


def compute_sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compute_feedback_content_hash(
    feedback_text: str,
    external_id: str | None = None,
    customer_id: str | None = None,
    rating: Decimal | float | None = None,
    feedback_date: datetime | None = None,
) -> str:
    normalized_text = " ".join(feedback_text.strip().lower().split())
    parts = [
        normalized_text,
        (external_id or "").strip().lower(),
        (customer_id or "").strip().lower(),
        f"{float(rating):.2f}" if rating is not None else "",
        feedback_date.astimezone(timezone.utc).isoformat() if feedback_date else "",
    ]
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()


def neutralize_csv_formula(value: str) -> str:
    """Protect exported CSV cells from spreadsheet formula injection without mutating stored raw text."""
    if value and value[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{value}"
    return value


def _normalize_header(header: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(header or "").strip().lower()).strip("_")


def _resolve_column_map(
    headers: list[str],
    explicit_mapping: dict[str, str] | None = None,
) -> dict[str, int]:
    normalized_headers = [_normalize_header(h) for h in headers]
    resolved: dict[str, int] = {}

    if explicit_mapping:
        for field_name, col_name in explicit_mapping.items():
            target = _normalize_header(col_name)
            if target in normalized_headers:
                resolved[field_name] = normalized_headers.index(target)

    for field_name, aliases in DEFAULT_COLUMN_ALIASES.items():
        if field_name in resolved:
            continue
        for alias in aliases:
            if alias in normalized_headers:
                resolved[field_name] = normalized_headers.index(alias)
                break

    if "feedback_text" not in resolved:
        raise ValueError(
            "Could not find a feedback text column. Include a column named "
            "'feedback_text', 'feedback', 'comment', 'message', or 'review', "
            "or provide a column_mapping."
        )
    return resolved


def _parse_rating(raw: Any) -> Decimal | None:
    if raw is None or str(raw).strip() == "":
        return None
    try:
        val = Decimal(str(raw).strip())
    except InvalidOperation as exc:
        raise ValueError(f"Invalid rating value: {raw!r}") from exc
    if val < 0 or val > 5:
        raise ValueError(f"Rating out of range (0-5): {raw!r}")
    return val.quantize(Decimal("0.01"))


def _parse_date(raw: Any) -> datetime | None:
    if raw is None or str(raw).strip() == "":
        return None
    if isinstance(raw, datetime):
        return raw if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    text = str(raw).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    for fmt in (None, "%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y", "%m/%d/%Y"):
        try:
            dt = datetime.fromisoformat(text) if fmt is None else datetime.strptime(text, fmt)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    raise ValueError(f"Invalid date format: {raw!r}")


def _clean_optional_str(raw: Any, max_len: int = 255) -> str | None:
    if raw is None:
        return None
    s = str(raw).strip()
    return s[:max_len] if s else None


def _build_parse_result(
    raw_rows: list[list[Any]],
    max_rows: int,
    column_mapping: dict[str, str] | None = None,
) -> ParseResult:
    if not raw_rows:
        return ParseResult(total_rows=0, rows=[], errors=[])

    headers = [str(cell or "").strip() for cell in raw_rows[0]]
    col_map = _resolve_column_map(headers, column_mapping)
    mapped_indices = set(col_map.values())

    data_rows = raw_rows[1:]
    if len(data_rows) > max_rows:
        raise ValueError(f"File exceeds maximum allowed rows ({max_rows}).")

    parsed: list[ParsedFeedbackRow] = []
    errors: list[dict[str, Any]] = []

    for idx, row in enumerate(data_rows, start=2):
        # Skip completely empty rows silently
        if not any(cell is not None and str(cell).strip() != "" for cell in row):
            continue

        def get_cell(field_name: str) -> Any:
            col_idx = col_map.get(field_name)
            if col_idx is None or col_idx >= len(row):
                return None
            return row[col_idx]

        try:
            text_raw = get_cell("feedback_text")
            feedback_text = str(text_raw).strip() if text_raw is not None else ""
            if not feedback_text:
                raise ValueError("Feedback text is required and cannot be empty.")

            rating = _parse_rating(get_cell("rating"))
            feedback_date = _parse_date(get_cell("feedback_date"))
            external_id = _clean_optional_str(get_cell("external_id"))
            customer_id = _clean_optional_str(get_cell("customer_id"))
            customer_name = _clean_optional_str(get_cell("customer_name"))

            metadata: dict[str, Any] = {}
            for col_idx, header in enumerate(headers):
                if col_idx in mapped_indices or not header or col_idx >= len(row):
                    continue
                val = row[col_idx]
                if val is not None and str(val).strip() != "":
                    metadata[header] = val.isoformat() if isinstance(val, datetime) else str(val).strip()

            content_hash = compute_feedback_content_hash(
                feedback_text=feedback_text,
                external_id=external_id,
                customer_id=customer_id,
                rating=rating,
                feedback_date=feedback_date,
            )

            parsed.append(
                ParsedFeedbackRow(
                    row_number=idx,
                    feedback_text=feedback_text,
                    content_hash=content_hash,
                    external_id=external_id,
                    customer_id=customer_id,
                    customer_name=customer_name,
                    rating=rating,
                    feedback_date=feedback_date,
                    metadata=metadata,
                )
            )
        except ValueError as exc:
            errors.append({"row": idx, "error": str(exc)})

    return ParseResult(total_rows=len(parsed) + len(errors), rows=parsed, errors=errors)


def parse_feedback_file(
    file_type: str,
    content: bytes,
    max_rows: int = 10_000,
    column_mapping: dict[str, str] | None = None,
) -> ParseResult:
    if file_type == "csv":
        try:
            decoded = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            decoded = content.decode("latin-1")
        reader = csv.reader(io.StringIO(decoded))
        raw_rows = list(reader)
        return _build_parse_result(raw_rows, max_rows=max_rows, column_mapping=column_mapping)

    if file_type == "xlsx":
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        try:
            ws = wb.active
            raw_rows = [list(row) for row in ws.iter_rows(values_only=True)]
        finally:
            wb.close()
        return _build_parse_result(raw_rows, max_rows=max_rows, column_mapping=column_mapping)

    raise ValueError(f"Unsupported file type: {file_type}")
