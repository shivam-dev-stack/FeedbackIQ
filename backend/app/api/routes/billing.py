import json
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.permissions import ORG_READ_ROLES, ORG_UPDATE_ROLES, OrgRole
from app.core.security import verify_csrf
from app.dependencies.auth import ActiveTenantContext, require_path_org_roles
from app.schemas.billing import (
    CheckoutRequest,
    CheckoutResponse,
    CreditLedgerEntryResponse,
    OrganizationBillingResponse,
    PlanResponse,
    VerifyPaymentRequest,
)
from app.services.audit_service import record_audit_event
from app.services.billing_service import BillingService

router = APIRouter(tags=["Billing & Credits"])

OWNER_ONLY = frozenset({OrgRole.OWNER})


@router.get("/plans", response_model=list[PlanResponse])
async def list_plans(db: AsyncSession = Depends(get_db)):
    plans = await BillingService(db).list_plans()
    return [PlanResponse.model_validate(p) for p in plans]


@router.get(
    "/organizations/{org_id}/billing",
    response_model=OrganizationBillingResponse,
)
async def get_organization_billing(
    org_id: UUID,
    _ctx: ActiveTenantContext = Depends(require_path_org_roles(ORG_READ_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    return await BillingService(db).get_billing_overview(org_id)


@router.get(
    "/organizations/{org_id}/billing/ledger",
    response_model=list[CreditLedgerEntryResponse],
)
async def list_credit_ledger(
    org_id: UUID,
    limit: int = Query(default=50, ge=1, le=200),
    _ctx: ActiveTenantContext = Depends(require_path_org_roles(ORG_UPDATE_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    service = BillingService(db)
    await service.get_or_provision_subscription(org_id)
    entries = await service.repo.list_ledger(org_id, limit=limit)
    return [CreditLedgerEntryResponse.model_validate(e) for e in entries]


@router.post(
    "/organizations/{org_id}/billing/checkout",
    response_model=CheckoutResponse,
    dependencies=[Depends(verify_csrf)],
)
async def create_checkout(
    org_id: UUID,
    data: CheckoutRequest,
    request: Request,
    ctx: ActiveTenantContext = Depends(require_path_org_roles(ORG_UPDATE_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    result = await BillingService(db).create_checkout_order(
        organization_id=org_id,
        plan_code=data.plan_code,
        currency=data.currency,
    )
    await record_audit_event(
        db,
        organization_id=org_id,
        actor_user_id=ctx.user.id,
        action="billing.checkout_created",
        resource_type="subscription",
        resource_id=result.order_id,
        metadata={"plan_code": data.plan_code, "currency": data.currency},
        request=request,
    )
    return result


@router.post(
    "/organizations/{org_id}/billing/verify-payment",
    response_model=OrganizationBillingResponse,
    dependencies=[Depends(verify_csrf)],
)
async def verify_payment(
    org_id: UUID,
    data: VerifyPaymentRequest,
    request: Request,
    ctx: ActiveTenantContext = Depends(require_path_org_roles(ORG_UPDATE_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    overview = await BillingService(db).verify_and_activate_checkout(
        organization_id=org_id,
        plan_code=data.plan_code,
        currency=data.currency,
        order_id=data.razorpay_order_id,
        payment_id=data.razorpay_payment_id,
        signature=data.razorpay_signature,
    )
    await record_audit_event(
        db,
        organization_id=org_id,
        actor_user_id=ctx.user.id,
        action="billing.plan_activated",
        resource_type="subscription",
        resource_id=data.razorpay_payment_id,
        metadata={"plan_code": data.plan_code, "currency": data.currency},
        request=request,
    )
    return overview


@router.post(
    "/organizations/{org_id}/billing/cancel",
    response_model=OrganizationBillingResponse,
    dependencies=[Depends(verify_csrf)],
)
async def cancel_subscription(
    org_id: UUID,
    request: Request,
    ctx: ActiveTenantContext = Depends(require_path_org_roles(OWNER_ONLY)),
    db: AsyncSession = Depends(get_db),
):
    overview = await BillingService(db).cancel_subscription(org_id)
    await record_audit_event(
        db,
        organization_id=org_id,
        actor_user_id=ctx.user.id,
        action="billing.cancel_scheduled",
        resource_type="subscription",
        resource_id=str(org_id),
        request=request,
    )
    return overview


@router.post("/webhooks/razorpay")
async def razorpay_webhook(
    request: Request,
    x_razorpay_signature: str | None = Header(default=None, alias="X-Razorpay-Signature"),
    db: AsyncSession = Depends(get_db),
):
    raw_body = await request.body()
    if not x_razorpay_signature:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing X-Razorpay-Signature header.",
        )
    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid JSON webhook payload.",
        )
    return await BillingService(db).handle_razorpay_webhook(
        raw_body=raw_body,
        signature=x_razorpay_signature,
        payload=payload,
    )
