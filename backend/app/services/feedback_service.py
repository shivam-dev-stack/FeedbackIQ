import math
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.feedback import FeedbackRecord
from app.repositories.feedback_repository import FeedbackRepository
from app.schemas.ingestion import FeedbackCreate
from app.services.billing_service import BillingService
from app.services.file_parser import compute_feedback_content_hash


class FeedbackService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = FeedbackRepository(db)

    async def create_single(
        self,
        *,
        organization_id: UUID,
        project_id: UUID,
        created_by: UUID,
        data: FeedbackCreate,
        source_type: str = "manual",
    ) -> tuple[FeedbackRecord, bool]:
        content_hash = compute_feedback_content_hash(
            feedback_text=data.feedback_text,
            external_id=data.external_id,
            customer_id=data.customer_id,
            rating=data.rating,
            feedback_date=data.feedback_date,
        )

        existing = await self.repo.existing_hashes(project_id, [content_hash])
        if content_hash in existing:
            # Return the existing row cleanly for idempotent API/manual retries
            items, _ = await self.repo.list_paginated(
                project_id=project_id, page=1, page_size=5, source_type=None
            )
            for item in items:
                if item.content_hash == content_hash:
                    return item, True
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Duplicate feedback record already exists in this project",
            )

        await BillingService(self.db).check_feedback_monthly_quota(organization_id, incoming_count=1)

        record = FeedbackRecord(
            organization_id=organization_id,
            project_id=project_id,
            document_id=None,
            created_by=created_by,
            source_type=source_type,
            row_number=None,
            external_id=data.external_id,
            feedback_text=data.feedback_text,
            content_hash=content_hash,
            customer_id=data.customer_id,
            customer_name=data.customer_name,
            rating=data.rating,
            feedback_date=data.feedback_date,
            metadata_=data.metadata,
        )
        try:
            await self.repo.add_many([record])
            await self.db.commit()
            await self.db.refresh(record)
            return record, False
        except IntegrityError:
            await self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Duplicate feedback record already exists in this project",
            )

    async def create_batch(
        self,
        *,
        organization_id: UUID,
        project_id: UUID,
        created_by: UUID,
        items: list[FeedbackCreate],
        source_type: str = "api",
    ) -> tuple[list[FeedbackRecord], int]:
        hashed_items: list[tuple[FeedbackCreate, str]] = []
        seen_in_batch: set[str] = set()
        skipped = 0

        for item in items:
            content_hash = compute_feedback_content_hash(
                feedback_text=item.feedback_text,
                external_id=item.external_id,
                customer_id=item.customer_id,
                rating=item.rating,
                feedback_date=item.feedback_date,
            )
            if content_hash in seen_in_batch:
                skipped += 1
                continue
            seen_in_batch.add(content_hash)
            hashed_items.append((item, content_hash))

        existing = await self.repo.existing_hashes(
            project_id, [h for _, h in hashed_items]
        )

        new_records: list[FeedbackRecord] = []
        for item, content_hash in hashed_items:
            if content_hash in existing:
                skipped += 1
                continue
            new_records.append(
                FeedbackRecord(
                    organization_id=organization_id,
                    project_id=project_id,
                    document_id=None,
                    created_by=created_by,
                    source_type=source_type,
                    row_number=None,
                    external_id=item.external_id,
                    feedback_text=item.feedback_text,
                    content_hash=content_hash,
                    customer_id=item.customer_id,
                    customer_name=item.customer_name,
                    rating=item.rating,
                    feedback_date=item.feedback_date,
                    metadata_=item.metadata,
                )
            )

        if new_records:
            await BillingService(self.db).check_feedback_monthly_quota(
                organization_id, incoming_count=len(new_records)
            )
            await self.repo.add_many(new_records)
            await self.db.commit()
            for record in new_records:
                await self.db.refresh(record)

        return new_records, skipped

    async def list_feedback(
        self,
        *,
        project_id: UUID,
        page: int,
        page_size: int,
        search: str | None = None,
        source_type: str | None = None,
        document_id: UUID | None = None,
        min_rating: float | None = None,
        max_rating: float | None = None,
    ) -> dict:
        items, total = await self.repo.list_paginated(
            project_id=project_id,
            page=page,
            page_size=page_size,
            search=search,
            source_type=source_type,
            document_id=document_id,
            min_rating=min_rating,
            max_rating=max_rating,
        )
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
        }

    async def get_feedback(self, feedback_id: UUID, project_id: UUID) -> FeedbackRecord:
        record = await self.repo.get_by_id_and_project(feedback_id, project_id)
        if record is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Feedback record not found",
            )
        return record

    async def delete_feedback(self, feedback_id: UUID, project_id: UUID) -> None:
        record = await self.get_feedback(feedback_id, project_id)
        await self.repo.delete(record)
        await self.db.commit()
