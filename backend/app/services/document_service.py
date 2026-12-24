import asyncio
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.storage import StorageProvider, get_storage_provider
from app.models.document import Document
from app.models.document_import_job import DocumentImportJob
from app.repositories.document_repository import DocumentRepository
from app.services.file_parser import (
    CONTENT_TYPES,
    compute_sha256_bytes,
    detect_file_type,
    sanitize_filename,
)


class DocumentService:
    def __init__(
        self,
        db: AsyncSession,
        storage: StorageProvider | None = None,
    ) -> None:
        self.db = db
        self.repo = DocumentRepository(db)
        self.storage = storage or get_storage_provider()

    async def create_upload_and_job(
        self,
        *,
        organization_id: UUID,
        project_id: UUID,
        uploaded_by: UUID,
        original_filename: str,
        content: bytes,
        name: str | None = None,
    ) -> tuple[Document, DocumentImportJob, bool]:
        if not content:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file is empty.",
            )

        if len(content) > settings.MAX_UPLOAD_SIZE_BYTES:
            max_mb = settings.MAX_UPLOAD_SIZE_BYTES // (1024 * 1024)
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File exceeds maximum allowed size ({max_mb} MB).",
            )

        try:
            file_type = detect_file_type(original_filename, content)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            )

        checksum = compute_sha256_bytes(content)
        existing = await self.repo.find_by_project_and_checksum(project_id, checksum)
        if existing is not None:
            jobs = await self.repo.list_jobs_for_document(existing.id)
            if jobs:
                return existing, jobs[0], True

        safe_name = sanitize_filename(original_filename)
        display_name = (name or safe_name).strip()[:255] or safe_name
        # Never embed user-supplied path segments in storage keys.
        storage_path = f"{organization_id}/{project_id}/{uuid4()}.{file_type}"

        try:
            await asyncio.to_thread(
                self.storage.upload,
                storage_path,
                content,
                CONTENT_TYPES[file_type],
            )
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Unable to store uploaded file. Please try again.",
            ) from exc

        try:
            doc = await self.repo.create(
                project_id=project_id,
                uploaded_by=uploaded_by,
                name=display_name,
                original_filename=safe_name,
                file_type=file_type,
                storage_path=storage_path,
                file_size_bytes=len(content),
                checksum=checksum,
            )
            job = await self.repo.create_import_job(
                document_id=doc.id,
                requested_by=uploaded_by,
            )
            await self.db.commit()
            await self.db.refresh(doc)
            await self.db.refresh(job)
            return doc, job, False
        except Exception:
            await self.db.rollback()
            await asyncio.to_thread(self.storage.delete, storage_path)
            raise

    async def list_documents(
        self, project_id: UUID
    ) -> list[tuple[Document, DocumentImportJob | None]]:
        docs = await self.repo.list_by_project(project_id)
        latest_jobs = await self.repo.get_latest_jobs_for_documents([d.id for d in docs])
        return [(doc, latest_jobs.get(doc.id)) for doc in docs]

    async def get_document(
        self, document_id: UUID, project_id: UUID
    ) -> tuple[Document, DocumentImportJob | None]:
        doc = await self.repo.get_by_id_and_project(document_id, project_id)
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found",
            )
        jobs = await self.repo.list_jobs_for_document(doc.id)
        return doc, (jobs[0] if jobs else None)

    async def get_import_job(
        self, job_id: UUID, project_id: UUID
    ) -> DocumentImportJob:
        job = await self.repo.get_job_by_id_and_project(job_id, project_id)
        if job is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Import job not found",
            )
        return job

    async def delete_document(
        self, document_id: UUID, project_id: UUID
    ) -> None:
        doc = await self.repo.get_by_id_and_project(document_id, project_id)
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found",
            )
        storage_path = doc.storage_path
        await self.repo.delete(doc)
        await self.db.commit()
        await asyncio.to_thread(self.storage.delete, storage_path)
