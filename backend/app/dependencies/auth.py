from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.permissions import OrgRole
from app.core.security import get_current_user
from app.models.organisation_member import OrganizationMember
from app.models.user import User
from app.repositories.organization_repository import OrganizationRepository
from app.repositories.user_repository import UserRepository


@dataclass(frozen=True)
class ActiveTenantContext:
    user: User
    membership: OrganizationMember

    @property
    def organization_id(self) -> UUID:
        return self.membership.organization_id

    @property
    def role(self) -> OrgRole:
        return OrgRole(self.membership.role)


async def get_current_app_user(
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> User:
    user_repo = UserRepository(db)
    user = await user_repo.get_by_auth_user_id(current_user.id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Application user not found",
        )
    return user


async def get_active_tenant_context(
    user: User = Depends(get_current_app_user),
    x_organization_id: UUID | None = Header(default=None, alias="X-Organization-Id"),
    db: AsyncSession = Depends(get_db),
) -> ActiveTenantContext:
    """Resolve the authenticated user's active organization membership safely.

    - If X-Organization-Id is provided, verify membership in that exact org (no cross-tenant access).
    - If omitted and the user belongs to exactly one org, use that org.
    - If omitted and the user belongs to multiple orgs, return 400 instead of raising MultipleResultsFound.
    """
    org_repo = OrganizationRepository(db)

    if x_organization_id is not None:
        membership = await org_repo.get_membership(x_organization_id, user.id)
        if membership is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User is not a member of the requested organization",
            )
        return ActiveTenantContext(user=user, membership=membership)

    rows = await org_repo.list_memberships_for_user(user.id)
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User is not a member of any organization",
        )

    if len(rows) > 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Multiple organizations found. Specify the X-Organization-Id header.",
        )

    membership, _ = rows[0]
    return ActiveTenantContext(user=user, membership=membership)


def require_org_roles(
    allowed_roles: frozenset[OrgRole],
) -> Callable[..., ActiveTenantContext]:
    """Require the active organization membership to hold one of the allowed roles."""

    def _dependency(
        ctx: ActiveTenantContext = Depends(get_active_tenant_context),
    ) -> ActiveTenantContext:
        if ctx.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this organization",
            )
        return ctx

    return _dependency


async def get_path_org_context(
    org_id: UUID,
    user: User = Depends(get_current_app_user),
    db: AsyncSession = Depends(get_db),
) -> ActiveTenantContext:
    """Resolve and verify membership for routes scoped by /organizations/{org_id}."""
    org_repo = OrganizationRepository(db)
    membership = await org_repo.get_membership(org_id, user.id)
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User is not a member of the requested organization",
        )
    return ActiveTenantContext(user=user, membership=membership)


def require_path_org_roles(
    allowed_roles: frozenset[OrgRole],
) -> Callable[..., ActiveTenantContext]:
    """Require the path-scoped organization membership to hold one of the allowed roles."""

    def _dependency(
        ctx: ActiveTenantContext = Depends(get_path_org_context),
    ) -> ActiveTenantContext:
        if ctx.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this organization",
            )
        return ctx

    return _dependency
