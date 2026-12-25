from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.permissions import (
    DOCUMENT_WRITE_ROLES,
    ORG_READ_ROLES,
    ORG_UPDATE_ROLES,
    PROJECT_READ_ROLES,
)
from app.core.config import settings
from app.core.rate_limit import make_rate_limit_dependency
from app.core.security import verify_csrf
from app.dependencies.auth import (
    ActiveTenantContext,
    require_org_roles,
    require_path_org_roles,
)
from app.repositories.ai_repository import AIRepository
from app.schemas.ai import (
    AIPolicyResponse,
    AIPolicyUpdate,
    AnalysisRunCreate,
    AnalysisRunResponse,
    ClusterResponse,
    FeedbackAnalysisResponse,
    TrendSnapshotResponse,
)
from app.services.analysis_service import AnalysisService, run_analysis_in_background
from app.services.project_service import ProjectService

router = APIRouter(tags=["AI Analysis & Policy"])


@router.get("/organizations/{org_id}/ai-policy", response_model=AIPolicyResponse)
async def get_ai_policy(
    org_id: UUID,
    _ctx: ActiveTenantContext = Depends(require_path_org_roles(ORG_READ_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    row = await AIRepository(db).get_policy(org_id)
    if row is None:
        return AIPolicyResponse(
            organization_id=org_id,
            allow_external_ai=False,
            allowed_providers=["local"],
            redact_pii_before_external=True,
            retain_raw_output=True,
            updated_at=None,
        )
    return AIPolicyResponse(
        organization_id=row.organization_id,
        allow_external_ai=row.allow_external_ai,
        allowed_providers=list(row.allowed_providers or ["local"]),
        redact_pii_before_external=row.redact_pii_before_external,
        retain_raw_output=row.retain_raw_output,
        updated_at=row.updated_at,
    )


@router.patch(
    "/organizations/{org_id}/ai-policy",
    response_model=AIPolicyResponse,
    dependencies=[Depends(verify_csrf)],
)
async def update_ai_policy(
    org_id: UUID,
    data: AIPolicyUpdate,
    ctx: ActiveTenantContext = Depends(require_path_org_roles(ORG_UPDATE_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    repo = AIRepository(db)
    row = await repo.upsert_policy(
        organization_id=org_id,
        updated_by=ctx.user.id,
        updates=data.model_dump(exclude_unset=True),
    )
    await db.commit()
    await db.refresh(row)
    return AIPolicyResponse(
        organization_id=row.organization_id,
        allow_external_ai=row.allow_external_ai,
        allowed_providers=list(row.allowed_providers or ["local"]),
        redact_pii_before_external=row.redact_pii_before_external,
        retain_raw_output=row.retain_raw_output,
        updated_at=row.updated_at,
    )


analysis_rate_limit = make_rate_limit_dependency(
    "analysis",
    settings.RATE_LIMIT_ANALYSIS_REQUESTS,
    settings.RATE_LIMIT_ANALYSIS_WINDOW_SECONDS,
)


@router.post(
    "/projects/{project_id}/analysis-runs",
    response_model=AnalysisRunResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(verify_csrf), Depends(analysis_rate_limit)],
)
async def trigger_analysis_run(
    project_id: UUID,
    data: AnalysisRunCreate,
    background_tasks: BackgroundTasks,
    ctx: ActiveTenantContext = Depends(require_org_roles(DOCUMENT_WRITE_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    await ProjectService(db).get_project(project_id, ctx.organization_id)
    service = AnalysisService(db)
    run = await service.queue_run(
        project_id=project_id,
        document_id=data.document_id,
        requested_by=ctx.user.id,
        reprocess_existing=data.reprocess_existing,
    )
    background_tasks.add_task(run_analysis_in_background, run.id, data.prefer_external)
    return AnalysisRunResponse.model_validate(run)


@router.get("/projects/{project_id}/analysis-runs", response_model=list[AnalysisRunResponse])
async def list_analysis_runs(
    project_id: UUID,
    ctx: ActiveTenantContext = Depends(require_org_roles(PROJECT_READ_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    await ProjectService(db).get_project(project_id, ctx.organization_id)
    runs = await AIRepository(db).list_runs(project_id)
    return [AnalysisRunResponse.model_validate(r) for r in runs]


@router.get("/projects/{project_id}/analysis-runs/{run_id}", response_model=AnalysisRunResponse)
async def get_analysis_run(
    project_id: UUID,
    run_id: UUID,
    ctx: ActiveTenantContext = Depends(require_org_roles(PROJECT_READ_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    await ProjectService(db).get_project(project_id, ctx.organization_id)
    run = await AIRepository(db).get_run(run_id, project_id)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis run not found")
    return AnalysisRunResponse.model_validate(run)


@router.get(
    "/projects/{project_id}/feedback/{feedback_id}/analysis",
    response_model=FeedbackAnalysisResponse,
)
async def get_feedback_analysis(
    project_id: UUID,
    feedback_id: UUID,
    ctx: ActiveTenantContext = Depends(require_org_roles(PROJECT_READ_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    await ProjectService(db).get_project(project_id, ctx.organization_id)
    row = await AIRepository(db).get_latest_analysis_for_feedback(feedback_id, project_id)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Analysis not found for this feedback record",
        )
    return FeedbackAnalysisResponse.model_validate(row)


@router.get("/projects/{project_id}/clusters", response_model=list[ClusterResponse])
async def list_clusters(
    project_id: UUID,
    run_id: UUID | None = Query(default=None),
    ctx: ActiveTenantContext = Depends(require_org_roles(PROJECT_READ_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    await ProjectService(db).get_project(project_id, ctx.organization_id)
    repo = AIRepository(db)
    target_run_id = run_id
    if target_run_id is None:
        latest = await repo.get_latest_completed_run(project_id)
        if latest is None:
            return []
        target_run_id = latest.id
    rows = await repo.list_clusters(project_id, target_run_id)
    return [ClusterResponse.model_validate(r) for r in rows]


@router.get("/projects/{project_id}/trends", response_model=list[TrendSnapshotResponse])
async def list_trends(
    project_id: UUID,
    run_id: UUID | None = Query(default=None),
    ctx: ActiveTenantContext = Depends(require_org_roles(PROJECT_READ_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    await ProjectService(db).get_project(project_id, ctx.organization_id)
    repo = AIRepository(db)
    target_run_id = run_id
    if target_run_id is None:
        latest = await repo.get_latest_completed_run(project_id)
        if latest is None:
            return []
        target_run_id = latest.id
    rows = await repo.list_trends(project_id, target_run_id)
    return [TrendSnapshotResponse.model_validate(r) for r in rows]
