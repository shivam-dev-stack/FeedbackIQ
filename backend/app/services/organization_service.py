import re
import secrets
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import (
    OrgRole,
    can_assign_role,
    can_manage_member,
)
from app.models.organisation_member import OrganizationMember
from app.models.organization import Organization
from app.models.user import User
from app.repositories.organization_repository import OrganizationRepository
from app.repositories.user_repository import UserRepository
from app.services.billing_service import BillingService

MAX_SLUG_ATTEMPTS = 5


def generate_slug(name: str) -> str:
    slug = name.lower().strip()
    slug = re.sub(r"[^a-z0-9]+", "-", slug).strip("-")
    if not slug:
        slug = "org"
    return slug[:140]


class OrganizationService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.org_repo = OrganizationRepository(db)
        self.user_repo = UserRepository(db)

    async def generate_unique_slug(self, name: str) -> str:
        base_slug = generate_slug(name)
        candidate = base_slug
        for _ in range(MAX_SLUG_ATTEMPTS):
            if await self.org_repo.get_by_slug(candidate) is None:
                return candidate
            suffix = secrets.token_hex(3)
            candidate = f"{base_slug[:140 - len(suffix) - 1]}-{suffix}"
        return f"{base_slug[:130]}-{secrets.token_hex(6)}"

    async def list_user_memberships(
        self, user_id: UUID
    ) -> list[tuple[OrganizationMember, Organization]]:
        return await self.org_repo.list_memberships_for_user(user_id)

    async def create_organization(
        self, user: User, name: str
    ) -> tuple[Organization, OrganizationMember]:
        try:
            slug = await self.generate_unique_slug(name)
            org = await self.org_repo.create(name=name, slug=slug)
            membership = await self.org_repo.add_member(
                organization_id=org.id,
                user_id=user.id,
                role=OrgRole.OWNER.value,
            )
            await self.db.commit()
            await self.db.refresh(org)
            await self.db.refresh(membership)
            return org, membership
        except IntegrityError:
            await self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Unable to create organization due to a conflict. Please try again.",
            )

    async def get_organization(self, organization_id: UUID) -> Organization:
        org = await self.org_repo.get_by_id(organization_id)
        if org is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Organization not found",
            )
        return org

    async def update_organization(
        self, organization_id: UUID, name: str
    ) -> Organization:
        org = await self.get_organization(organization_id)
        org.name = name
        await self.db.commit()
        await self.db.refresh(org)
        return org

    async def list_members(
        self, organization_id: UUID
    ) -> list[tuple[OrganizationMember, User, str | None]]:
        rows = await self.org_repo.list_members(organization_id)
        if not rows:
            return []

        auth_ids = [str(user.auth_user_id) for _, user in rows]
        email_map = await self._fetch_auth_emails(auth_ids)
        return [
            (member, user, email_map.get(str(user.auth_user_id)))
            for member, user in rows
        ]

    async def add_member_by_email(
        self,
        organization_id: UUID,
        actor_role: OrgRole,
        email: str,
        target_role: OrgRole,
    ) -> tuple[OrganizationMember, User, str]:
        if not can_assign_role(actor_role, target_role):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{actor_role.value}' cannot assign role '{target_role.value}'",
            )

        auth_row = await self.db.execute(
            text(
                "SELECT id, email FROM auth.users "
                "WHERE lower(email) = lower(:email) LIMIT 1"
            ),
            {"email": email.strip()},
        )
        matched = auth_row.first()
        if matched is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No registered account found for that email address",
            )

        target_auth_id, target_email = matched
        target_user = await self.user_repo.get_by_auth_user_id(target_auth_id)
        if target_user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Application profile not found for that account",
            )

        existing = await self.org_repo.get_membership(organization_id, target_user.id)
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="User is already a member of this organization",
            )

        await BillingService(self.db).check_member_quota(organization_id)

        try:
            member = await self.org_repo.add_member(
                organization_id=organization_id,
                user_id=target_user.id,
                role=target_role.value,
            )
            await self.db.commit()
            await self.db.refresh(member)
            return member, target_user, str(target_email)
        except IntegrityError:
            await self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="User is already a member of this organization",
            )

    async def update_member_role(
        self,
        organization_id: UUID,
        actor_role: OrgRole,
        member_id: UUID,
        new_role: OrgRole,
    ) -> tuple[OrganizationMember, User, str | None]:
        member = await self.org_repo.get_membership_by_id(organization_id, member_id)
        if member is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Organization member not found",
            )

        current_role = OrgRole(member.role)
        if current_role == OrgRole.OWNER:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot change the role of the organization owner",
            )

        if not can_manage_member(actor_role, current_role):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{actor_role.value}' cannot modify a member with role '{current_role.value}'",
            )

        if not can_assign_role(actor_role, new_role):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{actor_role.value}' cannot assign role '{new_role.value}'",
            )

        member.role = new_role.value
        await self.db.commit()
        await self.db.refresh(member)

        user = await self.user_repo.get_by_id(member.user_id)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Application user not found",
            )
        emails = await self._fetch_auth_emails([str(user.auth_user_id)])
        return member, user, emails.get(str(user.auth_user_id))

    async def remove_member(
        self,
        organization_id: UUID,
        actor_user: User,
        actor_role: OrgRole,
        member_id: UUID,
    ) -> None:
        member = await self.org_repo.get_membership_by_id(organization_id, member_id)
        if member is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Organization member not found",
            )

        target_role = OrgRole(member.role)
        if target_role == OrgRole.OWNER:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Organization owner cannot be removed",
            )

        is_self_leave = member.user_id == actor_user.id
        if not is_self_leave and not can_manage_member(actor_role, target_role):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{actor_role.value}' cannot remove a member with role '{target_role.value}'",
            )

        await self.org_repo.delete_member(member)
        await self.db.commit()

    async def _fetch_auth_emails(self, auth_user_ids: list[str]) -> dict[str, str]:
        if not auth_user_ids:
            return {}
        try:
            result = await self.db.execute(
                text(
                    "SELECT id::text, email FROM auth.users "
                    "WHERE id::text = ANY(:ids)"
                ),
                {"ids": auth_user_ids},
            )
            return {row[0]: row[1] for row in result.all() if row[1] is not None}
        except Exception:
            # On plain Postgres without auth.users (unit tests), fall back cleanly.
            return {}
