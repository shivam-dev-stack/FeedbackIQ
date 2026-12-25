from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

BillingCurrency = Literal["INR", "USD"]
PlanCode = Literal["free", "starter", "growth", "scale"]


class PlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str
    description: str
    price_usd_cents: int
    price_inr_paise: int
    billing_interval: str
    max_projects: int | None
    max_members: int | None
    max_feedback_per_month: int | None
    monthly_ai_credits: int
    allow_external_ai: bool
    features: list[str]
    sort_order: int


class BillingUsageSummary(BaseModel):
    projects_used: int
    projects_limit: int | None
    members_used: int
    members_limit: int | None
    feedback_this_month: int
    feedback_monthly_limit: int | None
    credits_balance: int
    credits_allocated: int
    local_nlp_cost_credits: int = 0
    external_ai_cost_per_record: int


class OrganizationBillingResponse(BaseModel):
    organization_id: UUID
    plan: PlanResponse
    status: str
    currency: BillingCurrency
    billing_provider: str
    current_period_start: datetime
    current_period_end: datetime
    cancel_at_period_end: bool
    razorpay_configured: bool
    usage: BillingUsageSummary


class CreditLedgerEntryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: UUID
    organization_id: UUID
    entry_type: str
    credits_delta: int
    balance_after: int
    analysis_run_id: UUID | None
    provider: str | None
    model_name: str | None
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None
    description: str
    metadata: dict[str, Any] = Field(validation_alias="metadata_")
    created_at: datetime


class CheckoutRequest(BaseModel):
    plan_code: Literal["starter", "growth", "scale"]
    currency: BillingCurrency = "INR"


class CheckoutResponse(BaseModel):
    provider: Literal["razorpay"]
    key_id: str
    order_id: str
    amount: int
    currency: BillingCurrency
    plan_code: str
    plan_name: str
    organization_id: UUID


class VerifyPaymentRequest(BaseModel):
    plan_code: Literal["starter", "growth", "scale"]
    currency: BillingCurrency = "INR"
    razorpay_order_id: str = Field(min_length=1, max_length=128)
    razorpay_payment_id: str = Field(min_length=1, max_length=128)
    razorpay_signature: str = Field(min_length=1, max_length=256)
