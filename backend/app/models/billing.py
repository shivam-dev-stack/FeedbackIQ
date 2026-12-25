import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Plan(Base):
    __tablename__ = "plans"

    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    price_usd_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    price_inr_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    billing_interval: Mapped[str] = mapped_column(String(16), nullable=False, default="month", server_default="month")
    max_projects: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_members: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_feedback_per_month: Mapped[int | None] = mapped_column(Integer, nullable=True)
    monthly_ai_credits: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    allow_external_ai: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    razorpay_plan_id_inr: Mapped[str | None] = mapped_column(String(128), nullable=True)
    razorpay_plan_id_usd: Mapped[str | None] = mapped_column(String(128), nullable=True)
    features: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    __table_args__ = (
        CheckConstraint("billing_interval IN ('month', 'year')", name="plans_interval_check"),
        CheckConstraint("price_usd_cents >= 0 AND price_inr_paise >= 0", name="plans_price_nonneg_check"),
        CheckConstraint("monthly_ai_credits >= 0", name="plans_credits_nonneg_check"),
        CheckConstraint(
            "(max_projects IS NULL OR max_projects >= 1) AND "
            "(max_members IS NULL OR max_members >= 1) AND "
            "(max_feedback_per_month IS NULL OR max_feedback_per_month >= 1)",
            name="plans_limits_positive_check",
        ),
    )


class OrganizationSubscription(Base):
    __tablename__ = "organization_subscriptions"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        primary_key=True,
    )
    plan_code: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("plans.code"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active", server_default="active")
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR", server_default="INR")
    billing_provider: Mapped[str] = mapped_column(String(24), nullable=False, default="manual", server_default="manual")
    provider_customer_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    provider_subscription_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    provider_order_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    current_period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    current_period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    credits_balance: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    credits_allocated: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'trialing', 'past_due', 'cancelled', 'pending')",
            name="org_sub_status_check",
        ),
        CheckConstraint("currency IN ('INR', 'USD')", name="org_sub_currency_check"),
        CheckConstraint("billing_provider IN ('manual', 'razorpay')", name="org_sub_provider_check"),
        CheckConstraint("credits_balance >= 0 AND credits_allocated >= 0", name="org_sub_credits_nonneg_check"),
        Index(
            "idx_org_sub_provider_subscription_id",
            "provider_subscription_id",
            unique=True,
            postgresql_where=provider_subscription_id.isnot(None),
        ),
    )


class CreditLedgerEntry(Base):
    __tablename__ = "credit_ledger"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=func.gen_random_uuid(),
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    entry_type: Mapped[str] = mapped_column(String(24), nullable=False)
    credits_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    balance_after: Mapped[int] = mapped_column(Integer, nullable=False)
    analysis_run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("analysis_runs.id", ondelete="SET NULL"),
        nullable=True,
    )
    provider: Mapped[str | None] = mapped_column(String(32), nullable=True)
    model_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    metadata_: Mapped[dict] = mapped_column("metadata", JSONB, nullable=False, default=dict, server_default="{}")
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    __table_args__ = (
        CheckConstraint(
            "entry_type IN ('grant', 'reset', 'deduct', 'refund', 'adjustment')",
            name="credit_ledger_entry_type_check",
        ),
        CheckConstraint("balance_after >= 0", name="credit_ledger_balance_nonneg_check"),
        Index("idx_credit_ledger_org_created_at", "organization_id", created_at.desc()),
        Index(
            "idx_credit_ledger_idempotency_key",
            "idempotency_key",
            unique=True,
            postgresql_where=idempotency_key.isnot(None),
        ),
    )


class BillingWebhookEvent(Base):
    __tablename__ = "billing_webhook_events"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=func.gen_random_uuid(),
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    event_id: Mapped[str] = mapped_column(String(128), nullable=False)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default="{}")
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    __table_args__ = (
        UniqueConstraint("provider", "event_id", name="billing_webhook_events_provider_event_key"),
    )
