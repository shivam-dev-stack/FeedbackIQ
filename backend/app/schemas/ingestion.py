from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

FeedbackSourceType = Literal["document", "manual", "api"]


class FeedbackCreate(BaseModel):
    feedback_text: str = Field(min_length=1, max_length=20_000)
    external_id: str | None = Field(default=None, max_length=255)
    customer_id: str | None = Field(default=None, max_length=255)
    customer_name: str | None = Field(default=None, max_length=255)
    rating: float | None = Field(default=None, ge=0, le=5)
    feedback_date: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("feedback_text")
    @classmethod
    def strip_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Feedback text cannot be blank")
        return stripped


class FeedbackBatchCreate(BaseModel):
    records: list[FeedbackCreate] = Field(min_length=1, max_length=1_000)


class FeedbackResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: UUID
    organization_id: UUID
    project_id: UUID
    document_id: UUID | None
    source_type: FeedbackSourceType
    row_number: int | None
    external_id: str | None
    feedback_text: str
    customer_id: str | None
    customer_name: str | None
    rating: float | None
    feedback_date: datetime | None
    metadata: dict[str, Any] = Field(validation_alias="metadata_")
    created_at: datetime


class FeedbackCreateResponse(BaseModel):
    record: FeedbackResponse
    duplicate: bool = False


class FeedbackBatchResponse(BaseModel):
    total_received: int
    imported_count: int
    skipped_duplicates: int
    records: list[FeedbackResponse]


class PaginatedFeedbackResponse(BaseModel):
    items: list[FeedbackResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class ImportJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    document_id: UUID
    status: str
    total_rows: int
    imported_rows: int
    skipped_rows: int
    failed_rows: int
    error_details: list[dict[str, Any]]
    attempts: int
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    name: str
    original_filename: str
    file_type: str
    file_size_bytes: int | None
    checksum: str | None
    total_records: int
    processed_records: int
    failed_records: int
    status: str
    created_at: datetime
    updated_at: datetime
    latest_job: ImportJobResponse | None = None


class DocumentUploadResponse(BaseModel):
    document: DocumentResponse
    job: ImportJobResponse
    duplicate_file: bool = False
