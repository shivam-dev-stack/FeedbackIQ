import json
from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.permissions import (
    DOCUMENT_DELETE_ROLES,
    DOCUMENT_WRITE_ROLES,
    PROJECT_READ_ROLES,
)
from app.core.security import verify_csrf
from app.dependencies.auth import ActiveTenantContext, require_org_roles
from app.schemas.ingestion import (
    DocumentResponse,
    DocumentUploadResponse,
    ImportJobResponse,
)
from app.services.document_service import DocumentService
from app.services.import_worker import run_import_job_in_background
from app.services.project_service import ProjectService

router = APIRouter(
    prefix="/projects/{project_id}",
    tags=["Documents & Imports"],
)


def _to_doc_response(doc, job) -> DocumentResponse:
    return DocumentResponse(
        id=doc.id,
        project_id=doc.project_id,
        name=doc.name,
        original_filename=doc.original_filename,
        file_type=doc.file_type,
        file_size_bytes=doc.file_size_bytes,
        checksum=doc.checksum,
        total_records=doc.total_records,
        processed_records=doc.processed_records,
        failed_records=doc.failed_records,
        status=doc.status,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
        latest_job=ImportJobResponse.model_validate(job) if job else None,
    )


@router.post(
    "/documents",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(verify_csrf)],
)
async def upload_document(
    project_id: UUID,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    name: str | None = Form(default=None),
    column_mapping: str | None = Form(default=None),
    ctx: ActiveTenantContext = Depends(require_org_roles(DOCUMENT_WRITE_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    await ProjectService(db).get_project(project_id, ctx.organization_id)

    parsed_mapping: dict[str, str] | None = None
    if column_mapping:
        try:
            raw_map = json.loads(column_mapping)
            if not isinstance(raw_map, dict):
                raise ValueError("column_mapping must be a JSON object")
            parsed_mapping = {str(k): str(v) for k, v in raw_map.items()}
        except (json.JSONDecodeError, ValueError) as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid column_mapping: {exc}",
            )

    content = await file.read()
    service = DocumentService(db)
    doc, job, duplicate_file = await service.create_upload_and_job(
        organization_id=ctx.organization_id,
        project_id=project_id,
        uploaded_by=ctx.user.id,
        original_filename=file.filename or "upload.csv",
        content=content,
        name=name,
    )

    if not duplicate_file:
        background_tasks.add_task(run_import_job_in_background, job.id, parsed_mapping)

    job_resp = ImportJobResponse.model_validate(job)
    return DocumentUploadResponse(
        document=_to_doc_response(doc, job),
        job=job_resp,
        duplicate_file=duplicate_file,
    )


@router.get("/documents", response_model=list[DocumentResponse])
async def list_documents(
    project_id: UUID,
    ctx: ActiveTenantContext = Depends(require_org_roles(PROJECT_READ_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    await ProjectService(db).get_project(project_id, ctx.organization_id)
    rows = await DocumentService(db).list_documents(project_id)
    return [_to_doc_response(doc, job) for doc, job in rows]


@router.get("/documents/{document_id}", response_model=DocumentResponse)
async def get_document(
    project_id: UUID,
    document_id: UUID,
    ctx: ActiveTenantContext = Depends(require_org_roles(PROJECT_READ_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    await ProjectService(db).get_project(project_id, ctx.organization_id)
    doc, job = await DocumentService(db).get_document(document_id, project_id)
    return _to_doc_response(doc, job)


@router.delete(
    "/documents/{document_id}",
    dependencies=[Depends(verify_csrf)],
)
async def delete_document(
    project_id: UUID,
    document_id: UUID,
    ctx: ActiveTenantContext = Depends(require_org_roles(DOCUMENT_DELETE_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    await ProjectService(db).get_project(project_id, ctx.organization_id)
    await DocumentService(db).delete_document(document_id, project_id)
    return {"success": True, "message": "Document deleted successfully"}


@router.get("/import-jobs/{job_id}", response_model=ImportJobResponse)
async def get_import_job(
    project_id: UUID,
    job_id: UUID,
    ctx: ActiveTenantContext = Depends(require_org_roles(PROJECT_READ_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    await ProjectService(db).get_project(project_id, ctx.organization_id)
    job = await DocumentService(db).get_import_job(job_id, project_id)
    return ImportJobResponse.model_validate(job)
