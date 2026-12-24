from dataclasses import dataclass
from uuid import UUID

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.organisation_member import OrganizationMember
from app.models.user import User


@dataclass(frozen=True)
class ActiveTenantContext:
    user: User
    membership: OrganizationMember


async def get_current_app_user(
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> User:
    result = await db.execute(
        select(User).where(User.auth_user_id == current_user.id)
    )
    user = result.scalar_one_or_none()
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
    if x_organization_id is not None:
        result = await db.execute(
            select(OrganizationMember).where(
                OrganizationMember.user_id == user.id,
                OrganizationMember.organization_id == x_organization_id,
            )
        )
        membership = result.scalar_one_or_none()
        if membership is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User is not a member of the requested organization",
            )
        return ActiveTenantContext(user=user, membership=membership)

    result = await db.execute(
        select(OrganizationMember).where(OrganizationMember.user_id == user.id)
    )
    memberships = result.scalars().all()

    if not memberships:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User is not a member of any organization",
        )

    if len(memberships) > 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Multiple organizations found. Specify the X-Organization-Id header.",
        )

    return ActiveTenantContext(user=user, membership=memberships[0])
