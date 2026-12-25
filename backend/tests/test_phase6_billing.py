"""Phase 6 tests: plans, quotas, AI credit ledger, and Razorpay signature/webhook verification."""

import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.services.billing_service import BillingService
from app.services.razorpay_provider import RazorpayProvider


def _make_plan(code: str, *, max_projects=1, max_members=2, max_feedback=250, credits=0, external=False):
    return SimpleNamespace(
        code=code,
        name=code.title(),
        description=f"{code} plan",
        price_usd_cents=0 if code == "free" else 1900,
        price_inr_paise=0 if code == "free" else 159900,
        billing_interval="month",
        max_projects=max_projects,
        max_members=max_members,
        max_feedback_per_month=max_feedback,
        monthly_ai_credits=credits,
        allow_external_ai=external,
        features=[],
        is_active=True,
        sort_order=0,
    )


def _make_sub(org_id, plan_code="free", credits_balance=0, credits_allocated=0):
    now = datetime.now(timezone.utc)
    return SimpleNamespace(
        organization_id=org_id,
        plan_code=plan_code,
        status="active",
        currency="INR",
        billing_provider="manual",
        provider_customer_id=None,
        provider_subscription_id=None,
        provider_order_id=None,
        current_period_start=now,
        current_period_end=now + timedelta(days=30),
        cancel_at_period_end=False,
        credits_balance=credits_balance,
        credits_allocated=credits_allocated,
    )


def test_razorpay_checkout_and_webhook_signature_verification():
    provider = RazorpayProvider(
        key_id="rzp_test_key",
        key_secret="test_secret_123",
        webhook_secret="whsec_456",
    )
    assert provider.is_configured is True

    valid_checkout_sig = hmac.new(
        b"test_secret_123", b"order_ABC|pay_XYZ", hashlib.sha256
    ).hexdigest()
    assert provider.verify_checkout_signature(
        order_id="order_ABC", payment_id="pay_XYZ", signature=valid_checkout_sig
    )
    assert not provider.verify_checkout_signature(
        order_id="order_ABC", payment_id="pay_XYZ", signature="tampered"
    )

    body = json.dumps({"event": "payment.captured"}).encode("utf-8")
    valid_wh_sig = hmac.new(b"whsec_456", body, hashlib.sha256).hexdigest()
    assert provider.verify_webhook_signature(raw_body=body, signature=valid_wh_sig)
    assert not provider.verify_webhook_signature(raw_body=body, signature="bad")


@pytest.mark.asyncio
async def test_project_and_member_and_feedback_quotas_return_402():
    org_id = uuid4()
    free = _make_plan("free", max_projects=1, max_members=2, max_feedback=250, credits=0, external=False)
    sub = _make_sub(org_id, "free")

    db = MagicMock()
    service = BillingService(db)
    service.repo = MagicMock()
    service.repo.get_subscription = AsyncMock(return_value=sub)
    service.repo.get_plan = AsyncMock(return_value=free)
    service.repo.count_projects = AsyncMock(return_value=1)
    service.repo.count_members = AsyncMock(return_value=2)
    service.repo.count_feedback_since = AsyncMock(return_value=249)

    with pytest.raises(HTTPException) as proj_exc:
        await service.check_project_quota(org_id)
    assert proj_exc.value.status_code == 402

    with pytest.raises(HTTPException) as mem_exc:
        await service.check_member_quota(org_id)
    assert mem_exc.value.status_code == 402

    # 249 + 1 == 250 allowed; 249 + 2 == 251 blocked
    await service.check_feedback_monthly_quota(org_id, incoming_count=1)
    with pytest.raises(HTTPException) as fb_exc:
        await service.check_feedback_monthly_quota(org_id, incoming_count=2)
    assert fb_exc.value.status_code == 402


@pytest.mark.asyncio
async def test_external_ai_gate_and_idempotent_credit_deduction():
    org_id = uuid4()
    run_id = uuid4()
    starter = _make_plan("starter", max_projects=5, max_members=5, max_feedback=2500, credits=1500, external=True)
    sub = _make_sub(org_id, "starter", credits_balance=10, credits_allocated=1500)

    db = MagicMock()
    db.flush = AsyncMock()
    service = BillingService(db)
    service.repo = MagicMock()
    service.repo.get_subscription = AsyncMock(return_value=sub)
    service.repo.get_plan = AsyncMock(return_value=starter)
    service.repo.get_ledger_by_idempotency_key = AsyncMock(return_value=None)
    service.repo.add_ledger_entry = AsyncMock()

    allowed, reason = await service.can_use_external_ai(org_id)
    assert allowed is True and reason is None

    charged = await service.charge_external_ai_credits(
        organization_id=org_id,
        analysis_run_id=run_id,
        uncached_records=4,
        provider="gemini",
        model_name="gemini-2.5-flash",
    )
    assert charged == 4
    assert sub.credits_balance == 6
    service.repo.add_ledger_entry.assert_awaited_once()

    # Replay same run_id -> idempotent, no double deduction
    service.repo.get_ledger_by_idempotency_key = AsyncMock(
        return_value=SimpleNamespace(credits_delta=-4)
    )
    charged_again = await service.charge_external_ai_credits(
        organization_id=org_id,
        analysis_run_id=run_id,
        uncached_records=4,
        provider="gemini",
        model_name="gemini-2.5-flash",
    )
    assert charged_again == 4
    assert sub.credits_balance == 6


@pytest.mark.asyncio
async def test_checkout_returns_503_when_razorpay_not_configured():
    db = MagicMock()
    provider = RazorpayProvider(key_id="", key_secret="", webhook_secret="")
    service = BillingService(db, provider=provider)
    with pytest.raises(HTTPException) as exc:
        await service.create_checkout_order(
            organization_id=uuid4(),
            plan_code="starter",
            currency="INR",
        )
    assert exc.value.status_code == 503
