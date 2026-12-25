import asyncio
import csv
import io
import json
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.permissions import (
    ORG_READ_ROLES,
    ORG_UPDATE_ROLES,
    PROJECT_READ_ROLES,
    OrgRole,
)
from app.core.security import verify_csrf
from app.core.storage import get_storage_provider
from app.dependencies.auth import (
    ActiveTenantContext,
    require_org_roles,
    require_path_org_roles,
)
from app.repositories.governance_repository import GovernanceRepository
from app.schemas.governance import (
    AuditLogResponse,
    OrganizationDeleteRequest,
    RetentionApplyResponse,
    RetentionPolicyResponse,
    RetentionPolicyUpdate,
)
from app.services.audit_service import record_audit_event
from app.services.file_parser import neutralize_csv_formula
from app.services.project_service import ProjectService

router = APIRouter(tags=["Governance & Export"])


def format_feedback_csv(records) -> str:
    """Serialize feedback records to CSV with spreadsheet formula-injection neutralization."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "id",
            "source_type",
            "external_id",
            "customer_id",
            "customer_name",
            "rating",
            "feedback_date",
            "feedback_text",
            "created_at",
        ]
    )
    for r in records:
        writer.writerow(
            [
                str(r.id),
                neutralize_csv_formula(r.source_type or ""),
                neutralize_csv_formula(r.external_id or ""),
                neutralize_csv_formula(r.customer_id or ""),
                neutralize_csv_formula(r.customer_name or ""),
                "" if r.rating is None else str(r.rating),
                r.feedback_date.isoformat() if r.feedback_date else "",
                neutralize_csv_formula(r.feedback_text or ""),
                r.created_at.isoformat() if r.created_at else "",
            ]
        )
    return buf.getvalue()


@router.get("/organizations/{org_id}/audit-logs", response_model=list[AuditLogResponse])
async def list_audit_logs(
    org_id: UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _ctx: ActiveTenantContext = Depends(require_path_org_roles(ORG_UPDATE_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    entries = await GovernanceRepository(db).list_audit_logs(
        org_id, limit=limit, offset=offset
    )
    return [AuditLogResponse.model_validate(e) for e in entries]


@router.get(
    "/organizations/{org_id}/retention-policy",
    response_model=RetentionPolicyResponse,
)
async def get_retention_policy(
    org_id: UUID,
    _ctx: ActiveTenantContext = Depends(require_path_org_roles(ORG_READ_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    row = await GovernanceRepository(db).get_retention_policy(org_id)
    if row is None:
        return RetentionPolicyResponse(
            organization_id=org_id,
            feedback_retention_days=None,
            delete_raw_files_after_import=False,
            updated_at=None,
        )
    return RetentionPolicyResponse(
        organization_id=row.organization_id,
        feedback_retention_days=row.feedback_retention_days,
        delete_raw_files_after_import=row.delete_raw_files_after_import,
        updated_at=row.updated_at,
    )


@router.patch(
    "/organizations/{org_id}/retention-policy",
    response_model=RetentionPolicyResponse,
    dependencies=[Depends(verify_csrf)],
)
async def update_retention_policy(
    org_id: UUID,
    data: RetentionPolicyUpdate,
    request: Request,
    ctx: ActiveTenantContext = Depends(require_path_org_roles(ORG_UPDATE_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    updates = data.model_dump(exclude_unset=True)
    row = await GovernanceRepository(db).upsert_retention_policy(
        organization_id=org_id,
        updated_by=ctx.user.id,
        updates=updates,
    )
    await record_audit_event(
        db,
        organization_id=org_id,
        actor_user_id=ctx.user.id,
        action="retention_policy.updated",
        resource_type="organization",
        resource_id=str(org_id),
        metadata=updates,
        request=request,
    )
    await db.commit()
    await db.refresh(row)
    return RetentionPolicyResponse(
        organization_id=row.organization_id,
        feedback_retention_days=row.feedback_retention_days,
        delete_raw_files_after_import=row.delete_raw_files_after_import,
        updated_at=row.updated_at,
    )


@router.post(
    "/organizations/{org_id}/retention-policy/apply",
    response_model=RetentionApplyResponse,
    dependencies=[Depends(verify_csrf)],
)
async def apply_retention_policy(
    org_id: UUID,
    request: Request,
    ctx: ActiveTenantContext = Depends(require_path_org_roles(frozenset({OrgRole.OWNER}))),
    db: AsyncSession = Depends(get_db),
):
    repo = GovernanceRepository(db)
    policy = await repo.get_retention_policy(org_id)
    if policy is None or policy.feedback_retention_days is None:
        return RetentionApplyResponse(
            organization_id=org_id,
            retention_days=None,
            deleted_feedback_count=0,
        )

    cutoff = datetime.now(timezone.utc) - timedelta(days=policy.feedback_retention_days)
    deleted_count = await repo.delete_feedback_older_than(org_id, cutoff)
    await record_audit_event(
        db,
        organization_id=org_id,
        actor_user_id=ctx.user.id,
        action="retention_policy.applied",
        resource_type="organization",
        resource_id=str(org_id),
        metadata={
            "retention_days": policy.feedback_retention_days,
            "deleted_feedback_count": deleted_count,
        },
        request=request,
    )
    await db.commit()
    return RetentionApplyResponse(
        organization_id=org_id,
        retention_days=policy.feedback_retention_days,
        deleted_feedback_count=deleted_count,
    )


@router.get("/projects/{project_id}/feedback-export")
async def export_project_feedback(
    project_id: UUID,
    request: Request,
    format: Literal["csv", "json"] = Query(default="csv"),
    ctx: ActiveTenantContext = Depends(require_org_roles(PROJECT_READ_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    project = await ProjectService(db).get_project(project_id, ctx.organization_id)
    records = await GovernanceRepository(db).list_all_project_feedback(project.id)

    await record_audit_event(
        db,
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.id,
        action="feedback.exported",
        resource_type="project",
        resource_id=str(project.id),
        metadata={"format": format, "record_count": len(records)},
        request=request,
    )
    await db.commit()

    if format == "json":
        payload = [
            {
                "id": str(r.id),
                "source_type": r.source_type,
                "external_id": r.external_id,
                "customer_id": r.customer_id,
                "customer_name": r.customer_name,
                "rating": float(r.rating) if r.rating is not None else None,
                "feedback_date": r.feedback_date.isoformat() if r.feedback_date else None,
                "feedback_text": r.feedback_text,
                "metadata": r.metadata_,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in records
        ]
        return Response(
            content=json.dumps(payload, indent=2),
            media_type="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="feedback-{project.id}.json"'
            },
        )

    csv_content = format_feedback_csv(records)
    return Response(
        content=csv_content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="feedback-{project.id}.csv"'
        },
    )


@router.delete(
    "/organizations/{org_id}",
    dependencies=[Depends(verify_csrf)],
)
async def delete_organization(
    org_id: UUID,
    data: OrganizationDeleteRequest,
    _ctx: ActiveTenantContext = Depends(require_path_org_roles(frozenset({OrgRole.OWNER}))),
    db: AsyncSession = Depends(get_db),
):
    """Permanently delete an organization and all tenant data (owner only + slug confirmation)."""
    repo = GovernanceRepository(db)
    org = await repo.get_organization(org_id)
    if org is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found",
        )
    if data.confirm_slug.strip() != org.slug:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Confirmation slug does not match this organization.",
        )

    storage_paths = await repo.list_storage_paths_for_org(org_id)
    await db.delete(org)
    await db.commit()

    storage = get_storage_provider()
    for path in storage_paths:
        await asyncio.to_thread(storage.delete, path)

    return {"success": True, "message": "Organization deleted permanently"}
