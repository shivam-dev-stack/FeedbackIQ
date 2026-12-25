"""Phase 2 feedback ingestion, CSV/XLSX parser, storage, and dedupe tests."""

import io
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from openpyxl import Workbook

from app.schemas.ingestion import FeedbackCreate
from app.services.document_service import DocumentService
from app.services.feedback_service import FeedbackService
from app.services.file_parser import (
    compute_feedback_content_hash,
    detect_file_type,
    neutralize_csv_formula,
    parse_feedback_file,
    sanitize_filename,
)


def test_sanitize_filename_blocks_path_traversal():
    assert sanitize_filename("../../etc/passwd.csv") == "passwd.csv"
    assert sanitize_filename("Q4 Reviews (Final)!.xlsx") == "Q4_Reviews_Final_.xlsx"


def test_detect_file_type_validates_extension_and_magic_bytes():
    assert detect_file_type("reviews.csv", b"feedback\nGreat app\n") == "csv"
    assert detect_file_type("reviews.xlsx", b"PK\x03\x04fakezip") == "xlsx"

    with pytest.raises(ValueError):
        detect_file_type("malware.exe", b"MZ...")
    with pytest.raises(ValueError):
        detect_file_type("spoofed.xlsx", b"not-a-zip")
    with pytest.raises(ValueError):
        detect_file_type("binary.csv", b"abc\x00def")


def test_parse_csv_with_bom_validation_and_metadata():
    csv_bytes = (
        "\ufeffcomment,score,author,channel,date\n"
        "Great dashboard!,5,Alice,AppStore,2026-10-01\n"
        ",4,Bob,Email,2026-10-02\n"
        "Too expensive,99,Cara,Web,2026-10-03\n"
        "   ,   ,   ,   ,   \n"
    ).encode("utf-8")

    result = parse_feedback_file("csv", csv_bytes)
    assert result.total_rows == 3
    assert len(result.rows) == 1
    assert len(result.errors) == 2

    row = result.rows[0]
    assert row.feedback_text == "Great dashboard!"
    assert float(row.rating) == 5.0
    assert row.customer_name == "Alice"
    assert row.metadata == {"channel": "AppStore"}


def test_parse_xlsx_real_workbook():
    wb = Workbook()
    ws = wb.active
    ws.append(["feedback_text", "rating", "customer_name", "external_id"])
    ws.append(["Fast onboarding!", 4.5, "Dana", "T-100"])
    ws.append(["Needs dark mode", 3, "Eli", "T-101"])
    buf = io.BytesIO()
    wb.save(buf)

    result = parse_feedback_file("xlsx", buf.getvalue())
    assert result.total_rows == 2
    assert len(result.errors) == 0
    assert [r.external_id for r in result.rows] == ["T-100", "T-101"]


def test_content_hash_and_csv_formula_neutralization():
    h1 = compute_feedback_content_hash("  Great   App! ", external_id="ID-1", rating=5)
    h2 = compute_feedback_content_hash("great app!", external_id="id-1", rating=5.0)
    assert h1 == h2

    assert neutralize_csv_formula("=HYPERLINK('http://evil')") == "'=HYPERLINK('http://evil')"
    assert neutralize_csv_formula("Normal text") == "Normal text"


@pytest.mark.asyncio
async def test_document_upload_rejects_empty_and_bad_type():
    db = MagicMock()
    storage = MagicMock()
    svc = DocumentService(db, storage=storage)

    with pytest.raises(HTTPException) as exc_info:
        await svc.create_upload_and_job(
            organization_id=uuid4(),
            project_id=uuid4(),
            uploaded_by=uuid4(),
            original_filename="empty.csv",
            content=b"",
        )
    assert exc_info.value.status_code == 400

    with pytest.raises(HTTPException) as exc_info:
        await svc.create_upload_and_job(
            organization_id=uuid4(),
            project_id=uuid4(),
            uploaded_by=uuid4(),
            original_filename="notes.pdf",
            content=b"%PDF-1.4",
        )
    assert exc_info.value.status_code == 400
    storage.upload.assert_not_called()


@pytest.mark.asyncio
async def test_feedback_batch_deduplicates_intra_batch_and_existing():
    org_id = uuid4()
    proj_id = uuid4()
    user_id = uuid4()

    db = MagicMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()

    svc = FeedbackService(db)
    existing_hash = compute_feedback_content_hash("Already stored")
    svc.repo = MagicMock()
    svc.repo.existing_hashes = AsyncMock(return_value={existing_hash})
    svc.repo.add_many = AsyncMock()

    items = [
        FeedbackCreate(feedback_text="Already stored"),
        FeedbackCreate(feedback_text="Brand new insight"),
        FeedbackCreate(feedback_text="  brand   new insight "),  # duplicate in batch
    ]
    from unittest.mock import patch as _patch
    with _patch("app.services.feedback_service.BillingService.check_feedback_monthly_quota", new=AsyncMock()):
        created, skipped = await svc.create_batch(
            organization_id=org_id,
            project_id=proj_id,
            created_by=user_id,
            items=items,
        )
    assert len(created) == 1
    assert skipped == 2
    svc.repo.add_many.assert_awaited_once()
