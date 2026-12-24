from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.permissions import (
    DOCUMENT_DELETE_ROLES,
    DOCUMENT_WRITE_ROLES,
    PROJECT_READ_ROLES,
)
from app.core.security import verify_csrf
from app.dependencies.auth import ActiveTenantContext, require_org_roles
from app.schemas.ingestion import (
    FeedbackBatchCreate,
    FeedbackBatchResponse,
    FeedbackCreate,
    FeedbackCreateResponse,
    FeedbackResponse,
    FeedbackSourceType,
    PaginatedFeedbackResponse,
)
from app.services.feedback_service import FeedbackService
from app.services.project_service import ProjectService

router = APIRouter(
    prefix="/projects/{project_id}/feedback",
    tags=["Feedback"],
)


@router.post(
    "",
    response_model=FeedbackCreateResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf)],
)
async def submit_feedback(
    project_id: UUID,
    data: FeedbackCreate,
    ctx: ActiveTenantContext = Depends(require_org_roles(DOCUMENT_WRITE_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    await ProjectService(db).get_project(project_id, ctx.organization_id)
    record, duplicate = await FeedbackService(db).create_single(
        organization_id=ctx.organization_id,
        project_id=project_id,
        created_by=ctx.user.id,
        data=data,
        source_type="manual",
    )
    return FeedbackCreateResponse(
        record=FeedbackResponse.model_validate(record),
        duplicate=duplicate,
    )


@router.post(
    "/batch",
    response_model=FeedbackBatchResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf)],
)
async def ingest_feedback_batch(
    project_id: UUID,
    data: FeedbackBatchCreate,
    ctx: ActiveTenantContext = Depends(require_org_roles(DOCUMENT_WRITE_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    await ProjectService(db).get_project(project_id, ctx.organization_id)
    records, skipped = await FeedbackService(db).create_batch(
        organization_id=ctx.organization_id,
        project_id=project_id,
        created_by=ctx.user.id,
        items=data.records,
        source_type="api",
    )
    return FeedbackBatchResponse(
        total_received=len(data.records),
        imported_count=len(records),
        skipped_duplicates=skipped,
        records=[FeedbackResponse.model_validate(r) for r in records],
    )


@router.get("", response_model=PaginatedFeedbackResponse)
async def list_feedback(
    project_id: UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    search: str | None = Query(default=None, max_length=200),
    source_type: FeedbackSourceType | None = Query(default=None),
    document_id: UUID | None = Query(default=None),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    max_rating: float | None = Query(default=None, ge=0, le=5),
    ctx: ActiveTenantContext = Depends(require_org_roles(PROJECT_READ_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    await ProjectService(db).get_project(project_id, ctx.organization_id)
    result = await FeedbackService(db).list_feedback(
        project_id=project_id,
        page=page,
        page_size=page_size,
        search=search,
        source_type=source_type,
        document_id=document_id,
        min_rating=min_rating,
        max_rating=max_rating,
    )
    return PaginatedFeedbackResponse(
        items=[FeedbackResponse.model_validate(item) for item in result["items"]],
        total=result["total"],
        page=result["page"],
        page_size=result["page_size"],
        total_pages=result["total_pages"],
    )


@router.get("/{feedback_id}", response_model=FeedbackResponse)
async def get_feedback(
    project_id: UUID,
    feedback_id: UUID,
    ctx: ActiveTenantContext = Depends(require_org_roles(PROJECT_READ_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    await ProjectService(db).get_project(project_id, ctx.organization_id)
    record = await FeedbackService(db).get_feedback(feedback_id, project_id)
    return FeedbackResponse.model_validate(record)


@router.delete(
    "/{feedback_id}",
    dependencies=[Depends(verify_csrf)],
)
async def delete_feedback(
    project_id: UUID,
    feedback_id: UUID,
    ctx: ActiveTenantContext = Depends(require_org_roles(DOCUMENT_DELETE_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    await ProjectService(db).get_project(project_id, ctx.organization_id)
    await FeedbackService(db).delete_feedback(feedback_id, project_id)
    return {"success": True, "message": "Feedback record deleted successfully"}
