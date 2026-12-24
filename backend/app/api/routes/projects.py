from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import verify_csrf
from app.dependencies.auth import ActiveTenantContext, get_active_tenant_context
from app.models.project import Project
from app.schemas.project import ProjectCreate, ProjectResponse, ProjectUpdate

router = APIRouter(
    prefix="/projects",
    tags=["Projects"],
)


@router.post(
    "/",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf)],
)
async def create_project(
    data: ProjectCreate,
    ctx: ActiveTenantContext = Depends(get_active_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    project = Project(
        organization_id=ctx.membership.organization_id,
        name=data.name,
        description=data.description,
        created_by=ctx.user.id,
    )

    db.add(project)
    await db.commit()
    await db.refresh(project)

    return ProjectResponse.model_validate(project)


@router.get("/", response_model=list[ProjectResponse])
async def get_projects(
    ctx: ActiveTenantContext = Depends(get_active_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Project)
        .where(Project.organization_id == ctx.membership.organization_id)
        .order_by(Project.created_at.desc())
    )
    projects = result.scalars().all()
    return [ProjectResponse.model_validate(project) for project in projects]


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: UUID,
    ctx: ActiveTenantContext = Depends(get_active_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Project).where(
            Project.id == project_id,
            Project.organization_id == ctx.membership.organization_id,
        )
    )
    project = result.scalar_one_or_none()
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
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
    ctx: ActiveTenantContext = Depends(get_active_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Project).where(
            Project.id == project_id,
            Project.organization_id == ctx.membership.organization_id,
        )
    )
    project = result.scalar_one_or_none()
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    updates = data.model_dump(exclude_unset=True)
    if "name" in updates and updates["name"] is not None:
        project.name = updates["name"]
    if "description" in updates:
        project.description = updates["description"]

    await db.commit()
    await db.refresh(project)

    return ProjectResponse.model_validate(project)


@router.delete("/{project_id}", dependencies=[Depends(verify_csrf)])
async def delete_project(
    project_id: UUID,
    ctx: ActiveTenantContext = Depends(get_active_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Project).where(
            Project.id == project_id,
            Project.organization_id == ctx.membership.organization_id,
        )
    )
    project = result.scalar_one_or_none()
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    await db.delete(project)
    await db.commit()

    return {
        "success": True,
        "message": "Project deleted successfully",
    }