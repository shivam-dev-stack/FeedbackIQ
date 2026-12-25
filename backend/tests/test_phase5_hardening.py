"""Phase 5 production hardening tests: rate limiting, JSON logs, error envelope, CSV safety, and delete guards."""

import json
import logging
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api.routes.governance import delete_organization, format_feedback_csv
from app.core.logging import JsonLogFormatter, request_id_ctx
from app.core.rate_limit import SlidingWindowRateLimiter
from app.schemas.governance import OrganizationDeleteRequest


def test_sliding_window_rate_limiter_enforces_limit_and_retry_after():
    limiter = SlidingWindowRateLimiter()
    assert limiter.check("auth:1.2.3.4", limit=2, window_seconds=60) == (True, 0)
    assert limiter.check("auth:1.2.3.4", limit=2, window_seconds=60) == (True, 0)
    allowed, retry_after = limiter.check("auth:1.2.3.4", limit=2, window_seconds=60)
    assert allowed is False
    assert retry_after >= 1
    # Separate IP bucket is unaffected
    assert limiter.check("auth:5.6.7.8", limit=2, window_seconds=60) == (True, 0)


def test_json_log_formatter_emits_structured_request_id():
    formatter = JsonLogFormatter()
    token = request_id_ctx.set("req-abc-123")
    try:
        record = logging.LogRecord(
            name="feedbackiq.test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="http_request",
            args=(),
            exc_info=None,
        )
        record.http_method = "GET"
        record.status_code = 200
        parsed = json.loads(formatter.format(record))
    finally:
        request_id_ctx.reset(token)

    assert parsed["level"] == "INFO"
    assert parsed["message"] == "http_request"
    assert parsed["request_id"] == "req-abc-123"
    assert parsed["http_method"] == "GET"
    assert parsed["status_code"] == 200


def test_format_feedback_csv_neutralizes_formula_injection():
    now = datetime.now(timezone.utc)
    rows = [
        SimpleNamespace(
            id=uuid4(),
            source_type="manual",
            external_id="=SUM(1,2)",
            customer_id="c1",
            customer_name="+evil",
            rating=1,
            feedback_date=now,
            feedback_text='@CMD("calc")',
            created_at=now,
        )
    ]
    out = format_feedback_csv(rows)
    assert "'=SUM(1,2)" in out
    assert "'+evil" in out
    assert "'@CMD" in out


@pytest.mark.asyncio
async def test_delete_organization_rejects_mismatched_confirmation_slug():
    org_id = uuid4()
    org = SimpleNamespace(id=org_id, slug="acme-corp")

    db = MagicMock()
    res = MagicMock()
    res.scalar_one_or_none.return_value = org
    db.execute = AsyncMock(return_value=res)
    db.delete = AsyncMock()

    with pytest.raises(HTTPException) as exc_info:
        await delete_organization(
            org_id=org_id,
            data=OrganizationDeleteRequest(confirm_slug="wrong-slug"),
            _ctx=MagicMock(),
            db=db,
        )
    assert exc_info.value.status_code == 400
    db.delete.assert_not_awaited()
