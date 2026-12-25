from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.permissions import (
    DOCUMENT_WRITE_ROLES,
    ORG_READ_ROLES,
    PROJECT_READ_ROLES,
)
from app.core.security import verify_csrf
from app.dependencies.auth import (
    ActiveTenantContext,
    require_org_roles,
    require_path_org_roles,
)
from app.schemas.analytics import (
    OrganizationAnalyticsResponse,
    ProjectAnalyticsResponse,
    RecommendationPriority,
    RecommendationResponse,
    RecommendationStatus,
    RecommendationStatusUpdate,
)
from app.services.analytics_service import AnalyticsService

router = APIRouter(tags=["Analytics & Recommendations"])


@router.get(
    "/organizations/{org_id}/analytics",
    response_model=OrganizationAnalyticsResponse,
)
async def get_organization_analytics(
    org_id: UUID,
    _ctx: ActiveTenantContext = Depends(require_path_org_roles(ORG_READ_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    return await AnalyticsService(db).get_organization_analytics(org_id)


@router.get(
    "/projects/{project_id}/analytics",
    response_model=ProjectAnalyticsResponse,
)
async def get_project_analytics(
    project_id: UUID,
    ctx: ActiveTenantContext = Depends(require_org_roles(PROJECT_READ_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    return await AnalyticsService(db).get_project_analytics(
        project_id=project_id,
        organization_id=ctx.organization_id,
    )


@router.get(
    "/projects/{project_id}/recommendations",
    response_model=list[RecommendationResponse],
)
async def list_recommendations(
    project_id: UUID,
    status: RecommendationStatus | None = Query(default=None),
    priority: RecommendationPriority | None = Query(default=None),
    run_id: UUID | None = Query(default=None),
    ctx: ActiveTenantContext = Depends(require_org_roles(PROJECT_READ_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    return await AnalyticsService(db).list_recommendations(
        project_id=project_id,
        organization_id=ctx.organization_id,
        status_filter=status,
        priority_filter=priority,
        run_id=run_id,
    )


@router.get(
    "/projects/{project_id}/recommendations/{recommendation_id}",
    response_model=RecommendationResponse,
)
async def get_recommendation(
    project_id: UUID,
    recommendation_id: UUID,
    ctx: ActiveTenantContext = Depends(require_org_roles(PROJECT_READ_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    return await AnalyticsService(db).get_recommendation_with_evidence(
        recommendation_id=recommendation_id,
        project_id=project_id,
        organization_id=ctx.organization_id,
    )


@router.patch(
    "/projects/{project_id}/recommendations/{recommendation_id}",
    response_model=RecommendationResponse,
    dependencies=[Depends(verify_csrf)],
)
async def update_recommendation_status(
    project_id: UUID,
    recommendation_id: UUID,
    data: RecommendationStatusUpdate,
    ctx: ActiveTenantContext = Depends(require_org_roles(DOCUMENT_WRITE_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    return await AnalyticsService(db).update_recommendation_status(
        recommendation_id=recommendation_id,
        project_id=project_id,
        organization_id=ctx.organization_id,
        new_status=data.status,
    )
