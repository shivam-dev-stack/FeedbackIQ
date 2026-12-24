"""Phase 1 multi-tenant RBAC, membership management, and cross-tenant tests."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api.routes.users import get_me
from app.core.permissions import (
    ORG_UPDATE_ROLES,
    PROJECT_WRITE_ROLES,
    OrgRole,
    can_assign_role,
    can_manage_member,
)
from app.dependencies.auth import (
    ActiveTenantContext,
    get_path_org_context,
    require_org_roles,
)
from app.models.organisation_member import OrganizationMember
from app.models.organization import Organization
from app.models.user import User
from app.services.organization_service import OrganizationService


def test_role_permission_matrix():
    assert can_assign_role(OrgRole.OWNER, OrgRole.ADMIN) is True
    assert can_assign_role(OrgRole.OWNER, OrgRole.ANALYST) is True
    assert can_assign_role(OrgRole.OWNER, OrgRole.VIEWER) is True
    assert can_assign_role(OrgRole.OWNER, OrgRole.OWNER) is False

    assert can_assign_role(OrgRole.ADMIN, OrgRole.ANALYST) is True
    assert can_assign_role(OrgRole.ADMIN, OrgRole.VIEWER) is True
    assert can_assign_role(OrgRole.ADMIN, OrgRole.ADMIN) is False
    assert can_assign_role(OrgRole.ADMIN, OrgRole.OWNER) is False

    assert can_assign_role(OrgRole.ANALYST, OrgRole.VIEWER) is False
    assert can_assign_role(OrgRole.VIEWER, OrgRole.VIEWER) is False

    assert can_manage_member(OrgRole.OWNER, OrgRole.OWNER) is False
    assert can_manage_member(OrgRole.OWNER, OrgRole.ADMIN) is True
    assert can_manage_member(OrgRole.ADMIN, OrgRole.ADMIN) is False
    assert can_manage_member(OrgRole.ADMIN, OrgRole.ANALYST) is True
    assert can_manage_member(OrgRole.ADMIN, OrgRole.VIEWER) is True
    assert can_manage_member(OrgRole.ANALYST, OrgRole.VIEWER) is False


def test_require_org_roles_enforces_project_and_org_permissions():
    checker = require_org_roles(PROJECT_WRITE_ROLES)
    org_id = uuid4()
    user = SimpleNamespace(id=uuid4())

    for allowed_role in (OrgRole.OWNER, OrgRole.ADMIN):
        ctx = ActiveTenantContext(
            user=user,
            membership=SimpleNamespace(organization_id=org_id, user_id=user.id, role=allowed_role.value),
        )
        assert checker(ctx) is ctx

    for denied_role in (OrgRole.ANALYST, OrgRole.VIEWER):
        ctx = ActiveTenantContext(
            user=user,
            membership=SimpleNamespace(organization_id=org_id, user_id=user.id, role=denied_role.value),
        )
        with pytest.raises(HTTPException) as exc_info:
            checker(ctx)
        assert exc_info.value.status_code == 403

    org_checker = require_org_roles(ORG_UPDATE_ROLES)
    viewer_ctx = ActiveTenantContext(
        user=user,
        membership=SimpleNamespace(organization_id=org_id, user_id=user.id, role="viewer"),
    )
    with pytest.raises(HTTPException) as exc_info:
        org_checker(viewer_ctx)
    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_path_org_context_rejects_non_member():
    user = SimpleNamespace(id=uuid4())
    db = MagicMock()
    res = MagicMock()
    res.scalar_one_or_none.return_value = None
    db.execute = AsyncMock(return_value=res)

    with pytest.raises(HTTPException) as exc_info:
        await get_path_org_context(org_id=uuid4(), user=user, db=db)
    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_organization_service_hierarchy_and_owner_protection():
    org_id = uuid4()
    owner_user = User(id=uuid4(), auth_user_id=uuid4(), full_name="Owner")
    other_user = User(id=uuid4(), auth_user_id=uuid4(), full_name="Admin 2")

    owner_member = OrganizationMember(id=uuid4(), organization_id=org_id, user_id=owner_user.id, role="owner")
    admin_member = OrganizationMember(id=uuid4(), organization_id=org_id, user_id=other_user.id, role="admin")

    db = MagicMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    db.delete = AsyncMock()
    db.flush = AsyncMock()

    svc = OrganizationService(db)
    svc.org_repo = MagicMock()
    svc.user_repo = MagicMock()

    # Admin cannot add another admin
    with pytest.raises(HTTPException) as exc_info:
        await svc.add_member_by_email(org_id, OrgRole.ADMIN, "x@example.com", OrgRole.ADMIN)
    assert exc_info.value.status_code == 403

    # Owner cannot assign owner role directly
    with pytest.raises(HTTPException) as exc_info:
        await svc.add_member_by_email(org_id, OrgRole.OWNER, "x@example.com", OrgRole.OWNER)
    assert exc_info.value.status_code == 403

    # Owner role cannot be changed
    svc.org_repo.get_membership_by_id = AsyncMock(return_value=owner_member)
    with pytest.raises(HTTPException) as exc_info:
        await svc.update_member_role(org_id, OrgRole.OWNER, owner_member.id, OrgRole.VIEWER)
    assert exc_info.value.status_code == 400

    # Admin cannot modify another admin
    svc.org_repo.get_membership_by_id = AsyncMock(return_value=admin_member)
    with pytest.raises(HTTPException) as exc_info:
        await svc.update_member_role(org_id, OrgRole.ADMIN, admin_member.id, OrgRole.VIEWER)
    assert exc_info.value.status_code == 403

    # Owner cannot be removed
    svc.org_repo.get_membership_by_id = AsyncMock(return_value=owner_member)
    with pytest.raises(HTTPException) as exc_info:
        await svc.remove_member(org_id, owner_user, OrgRole.OWNER, owner_member.id)
    assert exc_info.value.status_code == 400

    # Non-owner can self-leave
    svc.org_repo.get_membership_by_id = AsyncMock(return_value=admin_member)
    svc.org_repo.delete_member = AsyncMock()
    await svc.remove_member(org_id, other_user, OrgRole.ADMIN, admin_member.id)
    svc.org_repo.delete_member.assert_awaited_once_with(admin_member)


@pytest.mark.asyncio
async def test_me_returns_all_memberships():
    now = datetime.now(timezone.utc)
    auth_uid = uuid4()
    app_user = User(id=uuid4(), auth_user_id=auth_uid, full_name="Multi Org User")
    auth_user = SimpleNamespace(id=auth_uid, email="multi@example.com", email_confirmed_at=now)

    org1 = Organization(id=uuid4(), name="Org One", slug="org-one", created_at=now, updated_at=now)
    org2 = Organization(id=uuid4(), name="Org Two", slug="org-two", created_at=now, updated_at=now)
    m1 = OrganizationMember(id=uuid4(), organization_id=org1.id, user_id=app_user.id, role="owner", created_at=now)
    m2 = OrganizationMember(id=uuid4(), organization_id=org2.id, user_id=app_user.id, role="analyst", created_at=now)

    db = MagicMock()
    res = MagicMock()
    res.all.return_value = [(m1, org1), (m2, org2)]
    db.execute = AsyncMock(return_value=res)

    me = await get_me(auth_user=auth_user, app_user=app_user, db=db)
    assert me.email == "multi@example.com"
    assert len(me.memberships) == 2
    assert {m.role for m in me.memberships} == {OrgRole.OWNER, OrgRole.ANALYST}
