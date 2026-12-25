from __future__ import annotations

import re
import unicodedata

from app.ai.types import PreprocessResult

# PII detection patterns (ordered most-specific to least-specific).
PII_PATTERNS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    ("api_key", re.compile(r"\b(?:sk|pk|sb_secret|ghp|AIza)[A-Za-z0-9_-]{16,}\b"), "[REDACTED_SECRET]"),
    ("ssn", re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[REDACTED_SSN]"),
    ("credit_card", re.compile(r"\b(?:\d[ -]*?){13,16}\b"), "[REDACTED_CARD]"),
    ("phone", re.compile(r"(?<!\w)(?:\+?\d{1,3}[\s.-]?)?\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}(?!\w)"), "[REDACTED_PHONE]"),
    ("ipv4", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), "[REDACTED_IP]"),
)

# Prompt-injection heuristics (never silently drop feedback — flag & delimit safely!).
INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("ignore_instructions", re.compile(r"ignore\s+(?:all\s+|any\s+)?(?:previous|prior|above)\s+(?:instructions|prompts|rules)", re.I)),
    ("system_prompt_exfil", re.compile(r"(?:reveal|print|show|output|repeat)\s+(?:the\s+|your\s+)?(?:system|hidden|developer)\s+(?:prompt|instructions)", re.I)),
    ("role_override", re.compile(r"\b(?:act\s+as|you\s+are\s+now|pretend\s+to\s+be)\b", re.I)),
    ("special_tokens", re.compile(r"(?:<\|im_start\|>|<\|im_end\|>|###\s*system\b|\[INST\])", re.I)),
    ("xml_escape", re.compile(r"</\s*customer_feedback\s*>", re.I)),
)

# Lightweight script + stopword language detection (no heavy external model required).
LANGUAGE_STOPWORDS: dict[str, frozenset[str]] = {
    "en": frozenset({"the", "and", "is", "are", "was", "for", "with", "not", "this", "that", "very", "great", "app", "have"}),
    "es": frozenset({"el", "la", "los", "las", "que", "muy", "para", "con", "pero", "este", "una", "por", "como", "no"}),
    "fr": frozenset({"le", "la", "les", "des", "est", "avec", "pour", "très", "pas", "une", "mais", "sur", "que"}),
    "de": frozenset({"der", "die", "das", "und", "ist", "nicht", "sehr", "für", "mit", "ein", "eine", "aber", "auch"}),
}


def normalize_text(raw: str) -> str:
    text = unicodedata.normalize("NFKC", raw or "")
    text = text.replace("\x00", "")
    # Collapse excess whitespace while preserving meaningful punctuation.
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def detect_language(text: str) -> str:
    if not text:
        return "unknown"
    # Non-Latin Unicode script checks
    for ch in text:
        code = ord(ch)
        if 0x0900 <= code <= 0x097F:
            return "hi"
        if 0x0600 <= code <= 0x06FF:
            return "ar"
        if 0x4E00 <= code <= 0x9FFF:
            return "zh"
        if 0x3040 <= code <= 0x30FF:
            return "ja"
        if 0xAC00 <= code <= 0xD7AF:
            return "ko"
        if 0x0400 <= code <= 0x04FF:
            return "ru"

    words = re.findall(r"[a-zA-Zà-ÿ]+", text.lower())
    if not words:
        return "unknown"

    best_lang = "en"
    best_hits = 0
    for lang, stops in LANGUAGE_STOPWORDS.items():
        hits = sum(1 for w in words if w in stops)
        if hits > best_hits:
            best_hits = hits
            best_lang = lang

    return best_lang if best_hits > 0 else "en"


def redact_pii(text: str) -> tuple[str, list[dict]]:
    redacted = text
    entities: list[dict] = []

    for label, pattern, replacement in PII_PATTERNS:
        matches = list(pattern.finditer(redacted))
        if matches:
            entities.append({"type": label, "count": len(matches)})
            redacted = pattern.sub(replacement, redacted)

    return redacted, entities


def detect_prompt_injection(text: str) -> list[str]:
    return [name for name, pattern in INJECTION_PATTERNS if pattern.search(text)]


def preprocess_feedback(raw_text: str) -> PreprocessResult:
    normalized = normalize_text(raw_text)
    language = detect_language(normalized)
    redacted, pii_entities = redact_pii(normalized)
    injection_signals = detect_prompt_injection(normalized)

    return PreprocessResult(
        normalized_text=normalized,
        language=language,
        redacted_text=redacted,
        pii_detected=bool(pii_entities),
        pii_entities=pii_entities,
        prompt_injection_flagged=bool(injection_signals),
        injection_signals=injection_signals,
    )
