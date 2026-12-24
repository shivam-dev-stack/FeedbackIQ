from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document
from app.models.document_import_job import DocumentImportJob


class DocumentRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create(
        self,
        *,
        project_id: UUID,
        uploaded_by: UUID,
        name: str,
        original_filename: str,
        file_type: str,
        storage_path: str,
        file_size_bytes: int,
        checksum: str,
    ) -> Document:
        doc = Document(
            project_id=project_id,
            uploaded_by=uploaded_by,
            name=name,
            original_filename=original_filename,
            file_type=file_type,
            storage_path=storage_path,
            file_size_bytes=file_size_bytes,
            checksum=checksum,
            status="uploaded",
        )
        self.db.add(doc)
        await self.db.flush()
        return doc

    async def find_by_project_and_checksum(
        self, project_id: UUID, checksum: str
    ) -> Document | None:
        result = await self.db.execute(
            select(Document)
            .where(Document.project_id == project_id, Document.checksum == checksum)
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def list_by_project(self, project_id: UUID) -> list[Document]:
        result = await self.db.execute(
            select(Document)
            .where(Document.project_id == project_id)
            .order_by(Document.created_at.desc())
        )
        return list(result.scalars().all())

    async def get_by_id_and_project(
        self, document_id: UUID, project_id: UUID
    ) -> Document | None:
        result = await self.db.execute(
            select(Document).where(
                Document.id == document_id, Document.project_id == project_id
            )
        )
        return result.scalar_one_or_none()

    async def delete(self, document: Document) -> None:
        await self.db.delete(document)
        await self.db.flush()

    async def create_import_job(
        self, *, document_id: UUID, requested_by: UUID
    ) -> DocumentImportJob:
        job = DocumentImportJob(
            document_id=document_id,
            requested_by=requested_by,
            status="queued",
        )
        self.db.add(job)
        await self.db.flush()
        return job

    async def get_job_by_id_and_project(
        self, job_id: UUID, project_id: UUID
    ) -> DocumentImportJob | None:
        result = await self.db.execute(
            select(DocumentImportJob)
            .join(Document, Document.id == DocumentImportJob.document_id)
            .where(DocumentImportJob.id == job_id, Document.project_id == project_id)
        )
        return result.scalar_one_or_none()

    async def list_jobs_for_document(self, document_id: UUID) -> list[DocumentImportJob]:
        result = await self.db.execute(
            select(DocumentImportJob)
            .where(DocumentImportJob.document_id == document_id)
            .order_by(DocumentImportJob.created_at.desc())
        )
        return list(result.scalars().all())

    async def get_latest_jobs_for_documents(
        self, document_ids: list[UUID]
    ) -> dict[UUID, DocumentImportJob]:
        if not document_ids:
            return {}
        result = await self.db.execute(
            select(DocumentImportJob)
            .where(DocumentImportJob.document_id.in_(document_ids))
            .order_by(DocumentImportJob.document_id, DocumentImportJob.created_at.desc())
        )
        latest: dict[UUID, DocumentImportJob] = {}
        for job in result.scalars().all():
            if job.document_id not in latest:
                latest[job.document_id] = job
        return latest
