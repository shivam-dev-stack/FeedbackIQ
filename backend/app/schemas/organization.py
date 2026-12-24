from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.core.permissions import OrgRole


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Organization name cannot be blank")
        return stripped


class OrganizationUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=150)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Organization name cannot be blank")
        return stripped


class OrganizationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    slug: str
    role: OrgRole
    created_at: datetime
    updated_at: datetime


class MemberResponse(BaseModel):
    id: UUID
    organization_id: UUID
    user_id: UUID
    full_name: str | None
    email: str | None
    role: OrgRole
    created_at: datetime


class MemberAddRequest(BaseModel):
    email: EmailStr
    role: OrgRole = OrgRole.VIEWER


class MemberRoleUpdateRequest(BaseModel):
    role: OrgRole


class MembershipSummary(BaseModel):
    organization_id: UUID
    organization_name: str
    organization_slug: str
    role: OrgRole
    joined_at: datetime


class MeResponse(BaseModel):
    id: str
    app_user_id: UUID
    email: str
    full_name: str | None
    email_verified: bool
    memberships: list[MembershipSummary]
