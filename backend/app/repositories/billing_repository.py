from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.billing import (
    BillingWebhookEvent,
    CreditLedgerEntry,
    OrganizationSubscription,
    Plan,
)
from app.models.feedback import FeedbackRecord
from app.models.organisation_member import OrganizationMember
from app.models.project import Project


class BillingRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list_active_plans(self) -> list[Plan]:
        result = await self.db.execute(
            select(Plan)
            .where(Plan.is_active.is_(True))
            .order_by(Plan.sort_order.asc())
        )
        return list(result.scalars().all())

    async def get_plan(self, code: str) -> Plan | None:
        result = await self.db.execute(select(Plan).where(Plan.code == code))
        return result.scalar_one_or_none()

    async def get_subscription(
        self, organization_id: UUID, *, for_update: bool = False
    ) -> OrganizationSubscription | None:
        stmt = select(OrganizationSubscription).where(
            OrganizationSubscription.organization_id == organization_id
        )
        if for_update:
            stmt = stmt.with_for_update()
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_subscription_by_order(
        self, order_id: str
    ) -> OrganizationSubscription | None:
        result = await self.db.execute(
            select(OrganizationSubscription).where(
                OrganizationSubscription.provider_order_id == order_id
            )
        )
        return result.scalar_one_or_none()

    async def create_subscription(
        self, sub: OrganizationSubscription
    ) -> OrganizationSubscription:
        self.db.add(sub)
        await self.db.flush()
        return sub

    async def add_ledger_entry(self, entry: CreditLedgerEntry) -> CreditLedgerEntry:
        self.db.add(entry)
        await self.db.flush()
        return entry

    async def get_ledger_by_idempotency_key(
        self, idempotency_key: str
    ) -> CreditLedgerEntry | None:
        result = await self.db.execute(
            select(CreditLedgerEntry).where(
                CreditLedgerEntry.idempotency_key == idempotency_key
            )
        )
        return result.scalar_one_or_none()

    async def list_ledger(
        self, organization_id: UUID, limit: int = 50
    ) -> list[CreditLedgerEntry]:
        result = await self.db.execute(
            select(CreditLedgerEntry)
            .where(CreditLedgerEntry.organization_id == organization_id)
            .order_by(CreditLedgerEntry.created_at.desc())
            .limit(min(max(limit, 1), 200))
        )
        return list(result.scalars().all())

    async def count_projects(self, organization_id: UUID) -> int:
        result = await self.db.execute(
            select(func.count(Project.id)).where(
                Project.organization_id == organization_id
            )
        )
        return int(result.scalar_one() or 0)

    async def count_members(self, organization_id: UUID) -> int:
        result = await self.db.execute(
            select(func.count(OrganizationMember.id)).where(
                OrganizationMember.organization_id == organization_id
            )
        )
        return int(result.scalar_one() or 0)

    async def count_feedback_since(
        self, organization_id: UUID, since: datetime
    ) -> int:
        result = await self.db.execute(
            select(func.count(FeedbackRecord.id)).where(
                FeedbackRecord.organization_id == organization_id,
                FeedbackRecord.created_at >= since,
            )
        )
        return int(result.scalar_one() or 0)

    async def get_webhook_event(
        self, provider: str, event_id: str
    ) -> BillingWebhookEvent | None:
        result = await self.db.execute(
            select(BillingWebhookEvent).where(
                BillingWebhookEvent.provider == provider,
                BillingWebhookEvent.event_id == event_id,
            )
        )
        return result.scalar_one_or_none()

    async def add_webhook_event(
        self, event: BillingWebhookEvent
    ) -> BillingWebhookEvent:
        self.db.add(event)
        await self.db.flush()
        return event
