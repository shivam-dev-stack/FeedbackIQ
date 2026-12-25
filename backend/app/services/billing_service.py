import logging
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.billing import (
    BillingWebhookEvent,
    CreditLedgerEntry,
    OrganizationSubscription,
    Plan,
)
from app.repositories.billing_repository import BillingRepository
from app.schemas.billing import (
    BillingUsageSummary,
    CheckoutResponse,
    OrganizationBillingResponse,
    PlanResponse,
)
from app.services.razorpay_provider import PaymentProvider, RazorpayProvider

logger = logging.getLogger(__name__)

BILLING_PERIOD_DAYS = 30


class BillingService:
    def __init__(
        self,
        db: AsyncSession,
        provider: PaymentProvider | None = None,
    ) -> None:
        self.db = db
        self.repo = BillingRepository(db)
        self.provider = provider or RazorpayProvider()

    async def list_plans(self) -> list[Plan]:
        return await self.repo.list_active_plans()

    async def get_or_provision_subscription(
        self, organization_id: UUID, *, for_update: bool = False
    ) -> tuple[OrganizationSubscription, Plan]:
        sub = await self.repo.get_subscription(organization_id, for_update=for_update)
        now = datetime.now(timezone.utc)

        if sub is None:
            free_plan = await self.repo.get_plan("free")
            if free_plan is None:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Default free plan is not configured.",
                )
            sub = OrganizationSubscription(
                organization_id=organization_id,
                plan_code=free_plan.code,
                status="active",
                currency=settings.DEFAULT_BILLING_CURRENCY,
                billing_provider="manual",
                current_period_start=now,
                current_period_end=now + timedelta(days=BILLING_PERIOD_DAYS),
                cancel_at_period_end=False,
                credits_balance=free_plan.monthly_ai_credits,
                credits_allocated=free_plan.monthly_ai_credits,
            )
            await self.repo.create_subscription(sub)
            await self.repo.add_ledger_entry(
                CreditLedgerEntry(
                    organization_id=organization_id,
                    entry_type="grant",
                    credits_delta=free_plan.monthly_ai_credits,
                    balance_after=sub.credits_balance,
                    provider="system",
                    description="Initial Free plan provisioning.",
                    idempotency_key=f"init:{organization_id}",
                )
            )
            await self.db.commit()
            await self.db.refresh(sub)
            return sub, free_plan

        plan = await self.repo.get_plan(sub.plan_code)
        if plan is None:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Assigned plan not found.",
            )

        # Roll over billing period cleanly when elapsed (downgrades to free if cancel_at_period_end).
        if now >= sub.current_period_end:
            target_plan = plan
            if sub.cancel_at_period_end and sub.plan_code != "free":
                free_plan = await self.repo.get_plan("free")
                if free_plan is not None:
                    target_plan = free_plan
                    sub.plan_code = "free"
                    sub.billing_provider = "manual"
                    sub.cancel_at_period_end = False
                    sub.status = "active"
            sub.current_period_start = now
            sub.current_period_end = now + timedelta(days=BILLING_PERIOD_DAYS)
            old_balance = sub.credits_balance
            sub.credits_allocated = target_plan.monthly_ai_credits
            sub.credits_balance = target_plan.monthly_ai_credits
            period_key = f"reset:{organization_id}:{now.strftime('%Y%m%d%H')}"
            existing = await self.repo.get_ledger_by_idempotency_key(period_key)
            if existing is None:
                await self.repo.add_ledger_entry(
                    CreditLedgerEntry(
                        organization_id=organization_id,
                        entry_type="reset",
                        credits_delta=sub.credits_balance - old_balance,
                        balance_after=sub.credits_balance,
                        provider="system",
                        description=f"Monthly credit reset for {target_plan.name} plan.",
                        idempotency_key=period_key,
                    )
                )
            await self.db.commit()
            await self.db.refresh(sub)
            plan = target_plan

        return sub, plan

    async def get_billing_overview(self, organization_id: UUID) -> OrganizationBillingResponse:
        sub, plan = await self.get_or_provision_subscription(organization_id)
        projects_used = await self.repo.count_projects(organization_id)
        members_used = await self.repo.count_members(organization_id)
        feedback_used = await self.repo.count_feedback_since(
            organization_id, sub.current_period_start
        )

        return OrganizationBillingResponse(
            organization_id=organization_id,
            plan=PlanResponse.model_validate(plan),
            status=sub.status,
            currency=sub.currency,  # type: ignore[arg-type]
            billing_provider=sub.billing_provider,
            current_period_start=sub.current_period_start,
            current_period_end=sub.current_period_end,
            cancel_at_period_end=sub.cancel_at_period_end,
            razorpay_configured=self.provider.is_configured,
            usage=BillingUsageSummary(
                projects_used=projects_used,
                projects_limit=plan.max_projects,
                members_used=members_used,
                members_limit=plan.max_members,
                feedback_this_month=feedback_used,
                feedback_monthly_limit=plan.max_feedback_per_month,
                credits_balance=sub.credits_balance,
                credits_allocated=sub.credits_allocated,
                local_nlp_cost_credits=0,
                external_ai_cost_per_record=settings.AI_CREDITS_PER_EXTERNAL_RECORD,
            ),
        )

    async def check_project_quota(self, organization_id: UUID) -> None:
        _, plan = await self.get_or_provision_subscription(organization_id)
        if plan.max_projects is None:
            return
        used = await self.repo.count_projects(organization_id)
        if used >= plan.max_projects:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail=(
                    f"Project limit reached for the {plan.name} plan "
                    f"({used}/{plan.max_projects}). Upgrade your plan to create more projects."
                ),
            )

    async def check_member_quota(self, organization_id: UUID) -> None:
        _, plan = await self.get_or_provision_subscription(organization_id)
        if plan.max_members is None:
            return
        used = await self.repo.count_members(organization_id)
        if used >= plan.max_members:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail=(
                    f"Team member limit reached for the {plan.name} plan "
                    f"({used}/{plan.max_members}). Upgrade your plan to invite more members."
                ),
            )

    async def check_feedback_monthly_quota(
        self, organization_id: UUID, incoming_count: int = 1
    ) -> None:
        sub, plan = await self.get_or_provision_subscription(organization_id)
        if plan.max_feedback_per_month is None:
            return
        used = await self.repo.count_feedback_since(
            organization_id, sub.current_period_start
        )
        if used + max(incoming_count, 0) > plan.max_feedback_per_month:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail=(
                    f"Monthly feedback limit exceeded for the {plan.name} plan "
                    f"({used}/{plan.max_feedback_per_month} used). Upgrade your plan to ingest more feedback."
                ),
            )

    async def can_use_external_ai(self, organization_id: UUID) -> tuple[bool, str | None]:
        sub, plan = await self.get_or_provision_subscription(organization_id)
        if not plan.allow_external_ai:
            return False, f"External AI is not included in the {plan.name} plan."
        if sub.credits_balance < settings.AI_CREDITS_PER_EXTERNAL_RECORD:
            return False, "Insufficient AI credits remaining for this billing period."
        return True, None

    async def charge_external_ai_credits(
        self,
        *,
        organization_id: UUID,
        analysis_run_id: UUID,
        uncached_records: int,
        provider: str,
        model_name: str,
        prompt_tokens: int | None = None,
        completion_tokens: int | None = None,
        total_tokens: int | None = None,
    ) -> int:
        if uncached_records <= 0 or settings.AI_CREDITS_PER_EXTERNAL_RECORD <= 0:
            return 0

        idempotency_key = f"run:{analysis_run_id}"
        existing = await self.repo.get_ledger_by_idempotency_key(idempotency_key)
        if existing is not None:
            return abs(existing.credits_delta)

        sub, _ = await self.get_or_provision_subscription(
            organization_id, for_update=True
        )
        requested = uncached_records * settings.AI_CREDITS_PER_EXTERNAL_RECORD
        charged = min(requested, sub.credits_balance)
        if charged <= 0:
            return 0

        sub.credits_balance -= charged
        await self.repo.add_ledger_entry(
            CreditLedgerEntry(
                organization_id=organization_id,
                entry_type="deduct",
                credits_delta=-charged,
                balance_after=sub.credits_balance,
                analysis_run_id=analysis_run_id,
                provider=provider,
                model_name=model_name,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                description=f"External AI analysis ({uncached_records} uncached record(s)).",
                metadata_={"uncached_records": uncached_records, "requested_credits": requested},
                idempotency_key=idempotency_key,
            )
        )
        await self.db.flush()
        return charged

    async def create_checkout_order(
        self,
        *,
        organization_id: UUID,
        plan_code: str,
        currency: str,
    ) -> CheckoutResponse:
        if not self.provider.is_configured:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Razorpay is not configured on this server yet. Set RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET.",
            )

        plan = await self.repo.get_plan(plan_code)
        if plan is None or not plan.is_active or plan.code == "free":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid paid plan selected.",
            )

        amount_minor = plan.price_inr_paise if currency == "INR" else plan.price_usd_cents
        if amount_minor <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Plan {plan.name} has no price configured for {currency}.",
            )

        receipt = f"fiq-{str(organization_id)[:8]}-{plan.code}"
        order = await self.provider.create_order(
            amount_minor=amount_minor,
            currency=currency,
            receipt=receipt,
            notes={
                "organization_id": str(organization_id),
                "plan_code": plan.code,
                "currency": currency,
            },
        )
        order_id = str(order.get("id", ""))
        if not order_id:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Razorpay did not return an order ID.",
            )

        sub, _ = await self.get_or_provision_subscription(organization_id, for_update=True)
        sub.provider_order_id = order_id
        sub.currency = currency
        await self.db.commit()

        return CheckoutResponse(
            provider="razorpay",
            key_id=settings.RAZORPAY_KEY_ID or "",
            order_id=order_id,
            amount=amount_minor,
            currency=currency,  # type: ignore[arg-type]
            plan_code=plan.code,
            plan_name=plan.name,
            organization_id=organization_id,
        )

    async def activate_paid_plan(
        self,
        *,
        organization_id: UUID,
        plan_code: str,
        currency: str,
        payment_id: str,
        order_id: str | None = None,
    ) -> OrganizationSubscription:
        plan = await self.repo.get_plan(plan_code)
        if plan is None or plan.code == "free":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid paid plan code.",
            )

        idempotency_key = f"rzp_pay:{payment_id}"
        existing = await self.repo.get_ledger_by_idempotency_key(idempotency_key)
        sub, _ = await self.get_or_provision_subscription(organization_id, for_update=True)
        if existing is not None:
            return sub

        now = datetime.now(timezone.utc)
        old_balance = sub.credits_balance
        sub.plan_code = plan.code
        sub.status = "active"
        sub.currency = currency
        sub.billing_provider = "razorpay"
        if order_id:
            sub.provider_order_id = order_id
        sub.current_period_start = now
        sub.current_period_end = now + timedelta(days=BILLING_PERIOD_DAYS)
        sub.cancel_at_period_end = False
        sub.credits_allocated = plan.monthly_ai_credits
        sub.credits_balance = plan.monthly_ai_credits

        await self.repo.add_ledger_entry(
            CreditLedgerEntry(
                organization_id=organization_id,
                entry_type="grant",
                credits_delta=sub.credits_balance - old_balance,
                balance_after=sub.credits_balance,
                provider="razorpay",
                description=f"Activated {plan.name} plan ({currency}).",
                metadata_={"payment_id": payment_id, "order_id": order_id},
                idempotency_key=idempotency_key,
            )
        )
        await self.db.commit()
        await self.db.refresh(sub)
        return sub

    async def verify_and_activate_checkout(
        self,
        *,
        organization_id: UUID,
        plan_code: str,
        currency: str,
        order_id: str,
        payment_id: str,
        signature: str,
    ) -> OrganizationBillingResponse:
        if not self.provider.is_configured:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Razorpay is not configured on this server.",
            )

        if not self.provider.verify_checkout_signature(
            order_id=order_id, payment_id=payment_id, signature=signature
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid Razorpay payment signature.",
            )

        sub, _ = await self.get_or_provision_subscription(organization_id)
        if sub.provider_order_id and sub.provider_order_id != order_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Order ID does not match this organization's pending checkout.",
            )

        await self.activate_paid_plan(
            organization_id=organization_id,
            plan_code=plan_code,
            currency=currency,
            payment_id=payment_id,
            order_id=order_id,
        )
        return await self.get_billing_overview(organization_id)

    async def cancel_subscription(self, organization_id: UUID) -> OrganizationBillingResponse:
        sub, _ = await self.get_or_provision_subscription(organization_id, for_update=True)
        if sub.plan_code == "free":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Free plan cannot be cancelled.",
            )
        sub.cancel_at_period_end = True
        await self.db.commit()
        return await self.get_billing_overview(organization_id)

    async def handle_razorpay_webhook(
        self, *, raw_body: bytes, signature: str, payload: dict
    ) -> dict[str, object]:
        if not self.provider.verify_webhook_signature(raw_body=raw_body, signature=signature):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid webhook signature.",
            )

        event_type = str(payload.get("event") or "unknown")
        payment_entity = (
            payload.get("payload", {}).get("payment", {}).get("entity", {})
        )
        event_id = str(
            payload.get("event_id")
            or payment_entity.get("id")
            or f"{event_type}:{hash(raw_body)}"
        )

        if await self.repo.get_webhook_event("razorpay", event_id) is not None:
            return {"status": "duplicate", "event_id": event_id}

        await self.repo.add_webhook_event(
            BillingWebhookEvent(
                provider="razorpay",
                event_id=event_id,
                event_type=event_type,
                payload=payload,
            )
        )

        if event_type == "payment.captured":
            notes = payment_entity.get("notes") or {}
            org_id_raw = notes.get("organization_id")
            plan_code = notes.get("plan_code")
            currency = str(notes.get("currency") or payment_entity.get("currency") or "INR").upper()
            order_id = payment_entity.get("order_id")
            payment_id = str(payment_entity.get("id") or event_id)
            if org_id_raw and plan_code in ("starter", "growth", "scale"):
                try:
                    await self.activate_paid_plan(
                        organization_id=UUID(str(org_id_raw)),
                        plan_code=str(plan_code),
                        currency=currency if currency in ("INR", "USD") else "INR",
                        payment_id=payment_id,
                        order_id=str(order_id) if order_id else None,
                    )
                except Exception:
                    logger.exception("Failed to activate plan from Razorpay webhook %s", event_id)
                    raise
        elif event_type == "payment.failed":
            order_id = payment_entity.get("order_id")
            if order_id:
                sub = await self.repo.get_subscription_by_order(str(order_id))
                if sub and sub.plan_code != "free":
                    sub.status = "past_due"

        await self.db.commit()
        return {"status": "processed", "event_id": event_id}
