from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.feedback import FeedbackRecord


class FeedbackRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def existing_hashes(
        self, project_id: UUID, hashes: list[str]
    ) -> set[str]:
        if not hashes:
            return set()
        result = await self.db.execute(
            select(FeedbackRecord.content_hash).where(
                FeedbackRecord.project_id == project_id,
                FeedbackRecord.content_hash.in_(hashes),
            )
        )
        return {h for h in result.scalars().all() if h is not None}

    async def add_many(self, records: list[FeedbackRecord]) -> None:
        self.db.add_all(records)
        await self.db.flush()

    async def get_by_id_and_project(
        self, feedback_id: UUID, project_id: UUID
    ) -> FeedbackRecord | None:
        result = await self.db.execute(
            select(FeedbackRecord).where(
                FeedbackRecord.id == feedback_id,
                FeedbackRecord.project_id == project_id,
            )
        )
        return result.scalar_one_or_none()

    async def list_paginated(
        self,
        *,
        project_id: UUID,
        page: int = 1,
        page_size: int = 25,
        search: str | None = None,
        source_type: str | None = None,
        document_id: UUID | None = None,
        min_rating: float | None = None,
        max_rating: float | None = None,
    ) -> tuple[list[FeedbackRecord], int]:
        filters = [FeedbackRecord.project_id == project_id]
        if search:
            pattern = f"%{search.strip()}%"
            filters.append(
                or_(
                    FeedbackRecord.feedback_text.ilike(pattern),
                    FeedbackRecord.customer_name.ilike(pattern),
                    FeedbackRecord.external_id.ilike(pattern),
                )
            )
        if source_type:
            filters.append(FeedbackRecord.source_type == source_type)
        if document_id:
            filters.append(FeedbackRecord.document_id == document_id)
        if min_rating is not None:
            filters.append(FeedbackRecord.rating >= min_rating)
        if max_rating is not None:
            filters.append(FeedbackRecord.rating <= max_rating)

        total_result = await self.db.execute(
            select(func.count(FeedbackRecord.id)).where(*filters)
        )
        total = int(total_result.scalar_one())

        offset = (page - 1) * page_size
        items_result = await self.db.execute(
            select(FeedbackRecord)
            .where(*filters)
            .order_by(FeedbackRecord.created_at.desc(), FeedbackRecord.row_number.asc().nullslast())
            .offset(offset)
            .limit(page_size)
        )
        return list(items_result.scalars().all()), total

    async def delete(self, record: FeedbackRecord) -> None:
        await self.db.delete(record)
        await self.db.flush()
