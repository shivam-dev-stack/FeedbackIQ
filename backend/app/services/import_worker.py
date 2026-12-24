import asyncio
import logging
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.storage import StorageProvider, get_storage_provider
from app.models.document import Document
from app.models.document_import_job import DocumentImportJob
from app.models.feedback import FeedbackRecord
from app.models.project import Project
from app.repositories.feedback_repository import FeedbackRepository
from app.services.file_parser import parse_feedback_file

logger = logging.getLogger(__name__)

MAX_STORED_ERRORS = 100


async def execute_import_job(
    *,
    job_id: UUID,
    db: AsyncSession,
    storage: StorageProvider,
    column_mapping: dict[str, str] | None = None,
) -> None:
    """Process a queued DocumentImportJob idempotently."""
    job_result = await db.execute(
        select(DocumentImportJob).where(DocumentImportJob.id == job_id)
    )
    job = job_result.scalar_one_or_none()
    if job is None or job.status not in ("queued", "failed"):
        return

    doc_result = await db.execute(
        select(Document).where(Document.id == job.document_id)
    )
    doc = doc_result.scalar_one_or_none()
    if doc is None:
        job.status = "failed"
        job.error_details = [{"row": 0, "error": "Parent document not found"}]
        job.completed_at = datetime.now(timezone.utc)
        await db.commit()
        return

    proj_result = await db.execute(
        select(Project).where(Project.id == doc.project_id)
    )
    project = proj_result.scalar_one_or_none()
    if project is None:
        job.status = "failed"
        job.error_details = [{"row": 0, "error": "Parent project not found"}]
        job.completed_at = datetime.now(timezone.utc)
        await db.commit()
        return

    job.status = "processing"
    job.attempts = (job.attempts or 0) + 1
    job.started_at = datetime.now(timezone.utc)
    doc.status = "processing"
    await db.commit()

    try:
        file_bytes = await asyncio.to_thread(storage.download, doc.storage_path)
        parse_result = await asyncio.to_thread(
            parse_feedback_file,
            doc.file_type,
            file_bytes,
            settings.MAX_IMPORT_ROWS,
            column_mapping,
        )

        feedback_repo = FeedbackRepository(db)
        seen_in_file: set[str] = set()
        deduped_rows = []
        skipped_count = 0

        for row in parse_result.rows:
            if row.content_hash in seen_in_file:
                skipped_count += 1
                continue
            seen_in_file.add(row.content_hash)
            deduped_rows.append(row)

        existing_hashes = await feedback_repo.existing_hashes(
            project.id, [r.content_hash for r in deduped_rows]
        )

        records_to_insert: list[FeedbackRecord] = []
        for row in deduped_rows:
            if row.content_hash in existing_hashes:
                skipped_count += 1
                continue
            records_to_insert.append(
                FeedbackRecord(
                    organization_id=project.organization_id,
                    project_id=project.id,
                    document_id=doc.id,
                    created_by=job.requested_by,
                    source_type="document",
                    row_number=row.row_number,
                    external_id=row.external_id,
                    feedback_text=row.feedback_text,
                    content_hash=row.content_hash,
                    customer_id=row.customer_id,
                    customer_name=row.customer_name,
                    rating=row.rating,
                    feedback_date=row.feedback_date,
                    metadata_=row.metadata,
                )
            )

        if records_to_insert:
            await feedback_repo.add_many(records_to_insert)

        imported_count = len(records_to_insert)
        failed_count = len(parse_result.errors)

        job.total_rows = parse_result.total_rows
        job.imported_rows = imported_count
        job.skipped_rows = skipped_count
        job.failed_rows = failed_count
        job.error_details = parse_result.errors[:MAX_STORED_ERRORS]
        job.completed_at = datetime.now(timezone.utc)

        if failed_count == 0:
            job.status = "completed"
            doc.status = "completed"
        elif imported_count > 0 or skipped_count > 0:
            job.status = "partially_completed"
            doc.status = "partially_completed"
        else:
            job.status = "failed"
            doc.status = "failed"

        doc.total_records = parse_result.total_rows
        doc.processed_records = imported_count + skipped_count
        doc.failed_records = failed_count

        await db.commit()

    except ValueError as exc:
        await db.rollback()
        await _mark_job_failed(db, job_id, doc.id, str(exc))
    except Exception:
        logger.exception("Import job %s failed unexpectedly", job_id)
        await db.rollback()
        await _mark_job_failed(
            db, job_id, doc.id, "File processing failed unexpectedly."
        )


async def _mark_job_failed(
    db: AsyncSession, job_id: UUID, document_id: UUID, message: str
) -> None:
    job = (
        await db.execute(select(DocumentImportJob).where(DocumentImportJob.id == job_id))
    ).scalar_one_or_none()
    doc = (
        await db.execute(select(Document).where(Document.id == document_id))
    ).scalar_one_or_none()
    if job:
        job.status = "failed"
        job.error_details = [{"row": 0, "error": message}]
        job.completed_at = datetime.now(timezone.utc)
    if doc:
        doc.status = "failed"
    await db.commit()


async def run_import_job_in_background(
    job_id: UUID, column_mapping: dict[str, str] | None = None
) -> None:
    """FastAPI BackgroundTasks entrypoint with its own isolated DB session."""
    storage = get_storage_provider()
    async with AsyncSessionLocal() as db:
        await execute_import_job(
            job_id=job_id,
            db=db,
            storage=storage,
            column_mapping=column_mapping,
        )
