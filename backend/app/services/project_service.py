from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.project import Project
from app.repositories.project_repository import ProjectRepository
from app.services.billing_service import BillingService


class ProjectService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = ProjectRepository(db)

    async def create_project(
        self,
        organization_id: UUID,
        created_by: UUID,
        name: str,
        description: str | None,
        *,
        enforce_quota: bool = True,
    ) -> Project:
        if enforce_quota:
            await BillingService(self.db).check_project_quota(organization_id)
        project = await self.repo.create(
            organization_id=organization_id,
            name=name,
            description=description,
            created_by=created_by,
        )
        await self.db.commit()
        await self.db.refresh(project)
        return project

    async def list_projects(self, organization_id: UUID) -> list[Project]:
        return await self.repo.list_by_organization(organization_id)

    async def get_project(
        self, project_id: UUID, organization_id: UUID
    ) -> Project:
        project = await self.repo.get_by_id_and_organization(project_id, organization_id)
        if project is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Project not found",
            )
        return project

    async def update_project(
        self,
        project_id: UUID,
        organization_id: UUID,
        updates: dict[str, object],
    ) -> Project:
        project = await self.get_project(project_id, organization_id)
        if "name" in updates and updates["name"] is not None:
            project.name = str(updates["name"])
        if "description" in updates:
            desc = updates["description"]
            project.description = None if desc is None else str(desc)

        await self.db.commit()
        await self.db.refresh(project)
        return project

    async def delete_project(
        self, project_id: UUID, organization_id: UUID
    ) -> None:
        project = await self.get_project(project_id, organization_id)
        await self.repo.delete(project)
        await self.db.commit()
