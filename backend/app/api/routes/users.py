from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.permissions import OrgRole
from app.core.security import get_current_user
from app.dependencies.auth import get_current_app_user
from app.models.user import User
from app.schemas.organization import MembershipSummary, MeResponse
from app.services.organization_service import OrganizationService

router = APIRouter(tags=["Users"])


@router.get("/me", response_model=MeResponse)
async def get_me(
    auth_user=Depends(get_current_user),
    app_user: User = Depends(get_current_app_user),
    db: AsyncSession = Depends(get_db),
):
    service = OrganizationService(db)
    rows = await service.list_user_memberships(app_user.id)
    memberships = [
        MembershipSummary(
            organization_id=org.id,
            organization_name=org.name,
            organization_slug=org.slug,
            role=OrgRole(membership.role),
            joined_at=membership.created_at,
        )
        for membership, org in rows
    ]
    return MeResponse(
        id=str(auth_user.id),
        app_user_id=app_user.id,
        email=auth_user.email,
        full_name=app_user.full_name,
        email_verified=bool(getattr(auth_user, "email_confirmed_at", None)),
        memberships=memberships,
    )
