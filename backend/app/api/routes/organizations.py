from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.permissions import (
    ALL_ROLES,
    MEMBER_MANAGE_ROLES,
    ORG_READ_ROLES,
    ORG_UPDATE_ROLES,
    OrgRole,
)
from app.core.security import verify_csrf
from app.dependencies.auth import (
    ActiveTenantContext,
    get_current_app_user,
    require_path_org_roles,
)
from app.models.user import User
from app.schemas.organization import (
    MemberAddRequest,
    MemberResponse,
    MemberRoleUpdateRequest,
    OrganizationCreate,
    OrganizationResponse,
    OrganizationUpdate,
)
from app.services.organization_service import OrganizationService

router = APIRouter(
    prefix="/organizations",
    tags=["Organizations"],
)


def _to_org_response(org, role: OrgRole | str) -> OrganizationResponse:
    return OrganizationResponse(
        id=org.id,
        name=org.name,
        slug=org.slug,
        role=OrgRole(role),
        created_at=org.created_at,
        updated_at=org.updated_at,
    )


def _to_member_response(member, user, email: str | None) -> MemberResponse:
    return MemberResponse(
        id=member.id,
        organization_id=member.organization_id,
        user_id=member.user_id,
        full_name=user.full_name,
        email=email,
        role=OrgRole(member.role),
        created_at=member.created_at,
    )


@router.get("", response_model=list[OrganizationResponse])
@router.get("/", response_model=list[OrganizationResponse], include_in_schema=False)
async def list_organizations(
    user: User = Depends(get_current_app_user),
    db: AsyncSession = Depends(get_db),
):
    service = OrganizationService(db)
    rows = await service.list_user_memberships(user.id)
    return [_to_org_response(org, membership.role) for membership, org in rows]


@router.post(
    "",
    response_model=OrganizationResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf)],
)
@router.post(
    "/",
    response_model=OrganizationResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf)],
    include_in_schema=False,
)
async def create_organization(
    data: OrganizationCreate,
    user: User = Depends(get_current_app_user),
    db: AsyncSession = Depends(get_db),
):
    service = OrganizationService(db)
    org, membership = await service.create_organization(user=user, name=data.name)
    return _to_org_response(org, membership.role)


@router.get("/{org_id}", response_model=OrganizationResponse)
async def get_organization(
    org_id: UUID,
    ctx: ActiveTenantContext = Depends(require_path_org_roles(ORG_READ_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    service = OrganizationService(db)
    org = await service.get_organization(org_id)
    return _to_org_response(org, ctx.role)


@router.patch(
    "/{org_id}",
    response_model=OrganizationResponse,
    dependencies=[Depends(verify_csrf)],
)
async def update_organization(
    org_id: UUID,
    data: OrganizationUpdate,
    ctx: ActiveTenantContext = Depends(require_path_org_roles(ORG_UPDATE_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    service = OrganizationService(db)
    org = await service.update_organization(organization_id=org_id, name=data.name)
    return _to_org_response(org, ctx.role)


@router.get("/{org_id}/members", response_model=list[MemberResponse])
async def list_organization_members(
    org_id: UUID,
    _ctx: ActiveTenantContext = Depends(require_path_org_roles(ORG_READ_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    service = OrganizationService(db)
    rows = await service.list_members(org_id)
    return [_to_member_response(member, user, email) for member, user, email in rows]


@router.post(
    "/{org_id}/members",
    response_model=MemberResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf)],
)
async def add_organization_member(
    org_id: UUID,
    data: MemberAddRequest,
    ctx: ActiveTenantContext = Depends(require_path_org_roles(MEMBER_MANAGE_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    service = OrganizationService(db)
    member, user, email = await service.add_member_by_email(
        organization_id=org_id,
        actor_role=ctx.role,
        email=data.email,
        target_role=data.role,
    )
    return _to_member_response(member, user, email)


@router.patch(
    "/{org_id}/members/{member_id}",
    response_model=MemberResponse,
    dependencies=[Depends(verify_csrf)],
)
async def update_organization_member_role(
    org_id: UUID,
    member_id: UUID,
    data: MemberRoleUpdateRequest,
    ctx: ActiveTenantContext = Depends(require_path_org_roles(MEMBER_MANAGE_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    service = OrganizationService(db)
    member, user, email = await service.update_member_role(
        organization_id=org_id,
        actor_role=ctx.role,
        member_id=member_id,
        new_role=data.role,
    )
    return _to_member_response(member, user, email)


@router.delete(
    "/{org_id}/members/{member_id}",
    dependencies=[Depends(verify_csrf)],
)
async def remove_organization_member(
    org_id: UUID,
    member_id: UUID,
    ctx: ActiveTenantContext = Depends(require_path_org_roles(ALL_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    service = OrganizationService(db)
    await service.remove_member(
        organization_id=org_id,
        actor_user=ctx.user,
        actor_role=ctx.role,
        member_id=member_id,
    )
    return {"success": True, "message": "Member removed successfully"}
