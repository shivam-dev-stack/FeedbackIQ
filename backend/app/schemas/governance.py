from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: UUID
    organization_id: UUID
    actor_user_id: UUID | None
    action: str
    resource_type: str
    resource_id: str | None
    metadata: dict[str, Any] = Field(validation_alias="metadata_")
    ip_address: str | None
    request_id: str | None
    created_at: datetime


class RetentionPolicyResponse(BaseModel):
    organization_id: UUID
    feedback_retention_days: int | None
    delete_raw_files_after_import: bool
    updated_at: datetime | None = None


class RetentionPolicyUpdate(BaseModel):
    feedback_retention_days: int | None = Field(default=None, ge=1, le=3650)
    delete_raw_files_after_import: bool | None = None


class RetentionApplyResponse(BaseModel):
    organization_id: UUID
    retention_days: int | None
    deleted_feedback_count: int


class OrganizationDeleteRequest(BaseModel):
    confirm_slug: str = Field(min_length=1, max_length=150)
