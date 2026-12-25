from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document
from app.models.feedback import FeedbackRecord
from app.models.governance import AuditLog, OrganizationRetentionPolicy
from app.models.organization import Organization
from app.models.project import Project


class GovernanceRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create_audit_log(
        self,
        *,
        organization_id: UUID,
        actor_user_id: UUID | None,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
        metadata: dict | None = None,
        ip_address: str | None = None,
        request_id: str | None = None,
    ) -> AuditLog:
        entry = AuditLog(
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            action=action[:100],
            resource_type=resource_type[:60],
            resource_id=resource_id[:100] if resource_id else None,
            metadata_=metadata or {},
            ip_address=ip_address[:64] if ip_address else None,
            request_id=request_id[:64] if request_id else None,
        )
        self.db.add(entry)
        await self.db.flush()
        return entry

    async def list_audit_logs(
        self, organization_id: UUID, *, limit: int = 50, offset: int = 0
    ) -> list[AuditLog]:
        result = await self.db.execute(
            select(AuditLog)
            .where(AuditLog.organization_id == organization_id)
            .order_by(AuditLog.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def get_retention_policy(
        self, organization_id: UUID
    ) -> OrganizationRetentionPolicy | None:
        result = await self.db.execute(
            select(OrganizationRetentionPolicy).where(
                OrganizationRetentionPolicy.organization_id == organization_id
            )
        )
        return result.scalar_one_or_none()

    async def upsert_retention_policy(
        self, *, organization_id: UUID, updated_by: UUID, updates: dict
    ) -> OrganizationRetentionPolicy:
        policy = await self.get_retention_policy(organization_id)
        if policy is None:
            policy = OrganizationRetentionPolicy(
                organization_id=organization_id,
                feedback_retention_days=None,
                delete_raw_files_after_import=False,
                updated_by=updated_by,
            )
            self.db.add(policy)
        for key, value in updates.items():
            setattr(policy, key, value)
        policy.updated_by = updated_by
        await self.db.flush()
        return policy

    async def delete_feedback_older_than(
        self, organization_id: UUID, cutoff: datetime
    ) -> int:
        result = await self.db.execute(
            delete(FeedbackRecord).where(
                FeedbackRecord.organization_id == organization_id,
                FeedbackRecord.created_at < cutoff,
            )
        )
        return int(result.rowcount or 0)

    async def list_storage_paths_for_org(self, organization_id: UUID) -> list[str]:
        result = await self.db.execute(
            select(Document.storage_path)
            .join(Project, Project.id == Document.project_id)
            .where(Project.organization_id == organization_id)
        )
        return [row[0] for row in result.all() if row[0]]

    async def list_all_project_feedback(self, project_id: UUID) -> list[FeedbackRecord]:
        result = await self.db.execute(
            select(FeedbackRecord)
            .where(FeedbackRecord.project_id == project_id)
            .order_by(FeedbackRecord.created_at.asc())
        )
        return list(result.scalars().all())

    async def get_organization(self, organization_id: UUID) -> Organization | None:
        result = await self.db.execute(
            select(Organization).where(Organization.id == organization_id)
        )
        return result.scalar_one_or_none()
