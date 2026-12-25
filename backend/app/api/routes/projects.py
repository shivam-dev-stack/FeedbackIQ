from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.permissions import PROJECT_READ_ROLES, PROJECT_WRITE_ROLES
from app.core.security import verify_csrf
from app.dependencies.auth import ActiveTenantContext, require_org_roles
from app.schemas.project import ProjectCreate, ProjectResponse, ProjectUpdate
from app.services.project_service import ProjectService

router = APIRouter(
    prefix="/projects",
    tags=["Projects"],
)


@router.post(
    "",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf)],
)
@router.post(
    "/",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf)],
    include_in_schema=False,
)
async def create_project(
    data: ProjectCreate,
    ctx: ActiveTenantContext = Depends(require_org_roles(PROJECT_WRITE_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    service = ProjectService(db)
    project = await service.create_project(
        organization_id=ctx.organization_id,
        created_by=ctx.user.id,
        name=data.name,
        description=data.description,
    )
    return ProjectResponse.model_validate(project)


@router.get("", response_model=list[ProjectResponse])
@router.get("/", response_model=list[ProjectResponse], include_in_schema=False)
async def get_projects(
    ctx: ActiveTenantContext = Depends(require_org_roles(PROJECT_READ_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    service = ProjectService(db)
    projects = await service.list_projects(ctx.organization_id)
    return [ProjectResponse.model_validate(project) for project in projects]


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: UUID,
    ctx: ActiveTenantContext = Depends(require_org_roles(PROJECT_READ_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    service = ProjectService(db)
    project = await service.get_project(
        project_id=project_id,
        organization_id=ctx.organization_id,
    )
    return ProjectResponse.model_validate(project)


@router.patch(
    "/{project_id}",
    response_model=ProjectResponse,
    dependencies=[Depends(verify_csrf)],
)
async def update_project(
    project_id: UUID,
    data: ProjectUpdate,
    ctx: ActiveTenantContext = Depends(require_org_roles(PROJECT_WRITE_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    service = ProjectService(db)
    project = await service.update_project(
        project_id=project_id,
        organization_id=ctx.organization_id,
        updates=data.model_dump(exclude_unset=True),
    )
    return ProjectResponse.model_validate(project)


@router.delete("/{project_id}", dependencies=[Depends(verify_csrf)])
async def delete_project(
    project_id: UUID,
    ctx: ActiveTenantContext = Depends(require_org_roles(PROJECT_WRITE_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    service = ProjectService(db)
    await service.delete_project(
        project_id=project_id,
        organization_id=ctx.organization_id,
    )
    return {
        "success": True,
        "message": "Project deleted successfully",
    }
