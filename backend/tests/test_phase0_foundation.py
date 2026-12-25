"""Phase 0 / 0.1 foundation, auth security, and multi-tenant tests for FeedbackIQ.

Run from backend/ after installing requirements:
    pytest tests/test_phase0_foundation.py
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from starlette.requests import Request
from starlette.responses import Response

from app.api.routes.auth import (
    GENERIC_REGISTER_MESSAGE,
    generate_slug,
    login,
    logout,
    register,
)
from app.api.routes.projects import (
    create_project,
    delete_project,
    get_project,
    get_projects,
    update_project,
)
from app.core.config import Settings
from app.core.security import (
    clear_auth_cookies,
    get_current_user,
    set_auth_cookies,
    verify_csrf,
)
from app.dependencies.auth import ActiveTenantContext, get_active_tenant_context
from app.models.project import Project
from app.schemas.auth import LoginRequest, RegisterRequest
from app.schemas.project import ProjectCreate, ProjectUpdate

BASE_SETTINGS = {
    "DATABASE_URL": "postgresql+asyncpg://u:p@localhost:5432/db",
    "SUPABASE_URL": "https://example.supabase.co",
    "SUPABASE_ANON_KEY": "anon",
    "SUPABASE_SERVICE_ROLE_KEY": "service",
}


def _make_request(
    method: str = "POST",
    path: str = "/api/projects/",
    headers: dict[str, str] | None = None,
    cookies: dict[str, str] | None = None,
) -> Request:
    raw_headers = [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]
    if cookies:
        cookie_str = "; ".join(f"{k}={v}" for k, v in cookies.items())
        raw_headers.append((b"cookie", cookie_str.encode()))
    scope = {
        "type": "http",
        "method": method,
        "path": path,
        "headers": raw_headers,
    }
    return Request(scope)


def test_generate_slug_handles_empty_and_special_chars():
    assert generate_slug("Acme Corp!") == "acme-corp"
    assert generate_slug("   !!!   ") == "org"
    assert len(generate_slug("a" * 300)) <= 140


def test_cors_origins_parser_supports_csv_and_json():
    s_csv = Settings(**BASE_SETTINGS, CORS_ALLOWED_ORIGINS="http://localhost:3000, https://app.example.com")
    assert s_csv.CORS_ALLOWED_ORIGINS == ["http://localhost:3000", "https://app.example.com"]

    s_json = Settings(**BASE_SETTINGS, CORS_ALLOWED_ORIGINS='["https://one.example.com"]')
    assert s_json.CORS_ALLOWED_ORIGINS == ["https://one.example.com"]


def test_cookie_secure_and_production_config_guardrails():
    assert Settings(**BASE_SETTINGS, ENVIRONMENT="development").cookie_secure_effective is False
    assert Settings(
        **BASE_SETTINGS,
        ENVIRONMENT="production",
        FRONTEND_URL="https://app.example.com",
        CORS_ALLOWED_ORIGINS=["https://app.example.com"],
    ).cookie_secure_effective is True

    with pytest.raises(ValidationError):
        Settings(**BASE_SETTINGS, ENVIRONMENT="development", COOKIE_SAMESITE="none", COOKIE_SECURE=False)

    with pytest.raises(ValidationError):
        Settings(
            **BASE_SETTINGS,
            ENVIRONMENT="production",
            FRONTEND_URL="https://app.example.com",
            CORS_ALLOWED_ORIGINS=["https://app.example.com"],
            COOKIE_SECURE=False,
        )

    with pytest.raises(ValidationError):
        Settings(
            **BASE_SETTINGS,
            ENVIRONMENT="production",
            FRONTEND_URL="http://app.example.com",
            CORS_ALLOWED_ORIGINS=["https://app.example.com"],
        )

    with pytest.raises(ValidationError):
        Settings(
            **BASE_SETTINGS,
            ENVIRONMENT="production",
            FRONTEND_URL="https://app.example.com",
            CORS_ALLOWED_ORIGINS=["https://app.example.com"],
            SQL_ECHO=True,
        )

    with pytest.raises(ValidationError):
        Settings(**BASE_SETTINGS, REFRESH_TOKEN_COOKIE_PATH="api/auth")


def test_set_and_clear_auth_cookies_scope_refresh_path():
    response = Response()
    csrf_token = set_auth_cookies(response, "acc-123", "ref-456", expires_in=900)
    set_cookies = response.headers.getlist("set-cookie")

    assert any(
        "fiq_access_token=acc-123" in c and "HttpOnly" in c and "SameSite=lax" in c and "Path=/" in c
        for c in set_cookies
    )
    assert any(
        "fiq_refresh_token=ref-456" in c
        and "HttpOnly" in c
        and "SameSite=lax" in c
        and "Path=/api/auth" in c
        for c in set_cookies
    )
    assert any(f"fiq_csrf_token={csrf_token}" in c and "HttpOnly" not in c for c in set_cookies)

    clear_response = Response()
    clear_auth_cookies(clear_response)
    cleared = clear_response.headers.getlist("set-cookie")
    assert any("fiq_access_token=" in c and "Path=/" in c for c in cleared)
    assert any("fiq_refresh_token=" in c and "Path=/api/auth" in c for c in cleared)
    # Legacy path="/" cookie is also expired for smooth migration.
    assert any("fiq_refresh_token=" in c and "Path=/" in c and "Path=/api/auth" not in c for c in cleared)
    assert any("fiq_csrf_token=" in c and "Path=/" in c for c in cleared)


def test_verify_csrf_rejects_bad_origin_and_missing_or_mismatched_token():
    req_bad_origin = _make_request(
        method="POST",
        cookies={"fiq_access_token": "tok", "fiq_csrf_token": "abc"},
        headers={"Origin": "https://evil.example.com", "X-CSRF-Token": "abc"},
    )
    with pytest.raises(HTTPException) as exc_info:
        verify_csrf(req_bad_origin, credentials=None)
    assert exc_info.value.status_code == 403
    assert "Origin" in exc_info.value.detail

    req_missing = _make_request(
        method="POST",
        cookies={"fiq_access_token": "tok", "fiq_csrf_token": "abc"},
        headers={"Origin": "http://localhost:3000"},
    )
    with pytest.raises(HTTPException) as exc_info:
        verify_csrf(req_missing, credentials=None)
    assert exc_info.value.status_code == 403

    req_mismatch = _make_request(
        method="PATCH",
        cookies={"fiq_access_token": "tok", "fiq_csrf_token": "abc"},
        headers={"Origin": "http://localhost:3000", "X-CSRF-Token": "wrong"},
    )
    with pytest.raises(HTTPException) as exc_info:
        verify_csrf(req_mismatch, credentials=None)
    assert exc_info.value.status_code == 403


def test_verify_csrf_allows_valid_same_origin_and_bearer_auth():
    req_ok = _make_request(
        method="DELETE",
        cookies={"fiq_access_token": "tok", "fiq_csrf_token": "abc"},
        headers={"Origin": "http://localhost:3000", "X-CSRF-Token": "abc"},
    )
    verify_csrf(req_ok, credentials=None)

    req_bearer = _make_request(
        method="POST",
        cookies={"fiq_access_token": "tok"},
        headers={"Origin": "https://api-client.example.com"},
    )
    verify_csrf(req_bearer, credentials=SimpleNamespace(scheme="Bearer", credentials="jwt"))


@pytest.mark.asyncio
async def test_register_response_parity_prevents_account_enumeration():
    req_data = RegisterRequest(
        email="user@example.com",
        password="StrongPassword123!",
        organization_name="Acme Inc",
        owner_name="Ada Lovelace",
    )

    # New account response
    new_client = MagicMock()
    new_client.auth.sign_up.return_value = SimpleNamespace(
        user=SimpleNamespace(id=uuid4(), identities=[{"id": "1"}])
    )
    db = MagicMock()
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()
    slug_result = MagicMock()
    slug_result.scalar_one_or_none.return_value = None
    db.execute = AsyncMock(return_value=slug_result)

    with patch("app.api.routes.auth.create_anon_client", return_value=new_client):
        res_new = await register(req_data, db=db)

    # Existing / obfuscated Supabase response (identities == [])
    dup_client = MagicMock()
    dup_client.auth.sign_up.return_value = SimpleNamespace(
        user=SimpleNamespace(id=uuid4(), identities=[])
    )
    db_dup = MagicMock()
    db_dup.add = MagicMock()

    with patch("app.api.routes.auth.create_anon_client", return_value=dup_client):
        res_dup = await register(req_data, db=db_dup)

    assert res_new == res_dup
    assert set(res_new.keys()) == {"success", "message", "requires_email_verification"}
    assert "user_id" not in res_new
    assert res_new["message"] == GENERIC_REGISTER_MESSAGE
    db_dup.add.assert_not_called()


@pytest.mark.asyncio
async def test_register_db_failure_rolls_back_and_cleans_up_auth_user():
    auth_uid = uuid4()
    fake_client = MagicMock()
    fake_client.auth.sign_up.return_value = SimpleNamespace(
        user=SimpleNamespace(id=auth_uid, identities=[{"id": "1"}])
    )
    db = MagicMock()
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock(side_effect=IntegrityError("stmt", {}, Exception("dup")))
    db.rollback = AsyncMock()
    slug_result = MagicMock()
    slug_result.scalar_one_or_none.return_value = None
    db.execute = AsyncMock(return_value=slug_result)

    with (
        patch("app.api.routes.auth.create_anon_client", return_value=fake_client),
        patch("app.api.routes.auth._cleanup_orphaned_auth_user") as cleanup_mock,
    ):
        with pytest.raises(HTTPException) as exc_info:
            await register(
                RegisterRequest(
                    email="new@example.com",
                    password="StrongPassword123!",
                    organization_name="Acme",
                    owner_name="Test Owner",
                ),
                db=db,
            )

    assert exc_info.value.status_code == 409
    db.rollback.assert_awaited_once()
    cleanup_mock.assert_called_once_with(str(auth_uid))


@pytest.mark.asyncio
async def test_unverified_account_rejected_on_login_and_get_current_user():
    unverified_user = SimpleNamespace(id=uuid4(), email="u@example.com", email_confirmed_at=None)
    fake_client = MagicMock()
    fake_client.auth.sign_in_with_password.return_value = SimpleNamespace(
        user=unverified_user,
        session=SimpleNamespace(access_token="a", refresh_token="r", expires_in=3600),
    )
    resp = Response()
    with patch("app.api.routes.auth.create_anon_client", return_value=fake_client):
        with pytest.raises(HTTPException) as exc_info:
            await login(LoginRequest(email="u@example.com", password="Password123!"), response=resp)
    assert exc_info.value.status_code == 403

    fake_client.auth.get_user.return_value = SimpleNamespace(user=unverified_user)
    with patch("app.core.security.create_anon_client", return_value=fake_client):
        with pytest.raises(HTTPException) as exc_info:
            get_current_user(token="unverified-jwt")
    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_logout_revokes_via_refresh_token_when_access_token_expired():
    req = _make_request(
        method="POST",
        path="/api/auth/logout",
        cookies={
            "fiq_access_token": "expired-jwt",
            "fiq_refresh_token": "valid-refresh",
            "fiq_csrf_token": "csrf-1",
        },
        headers={"Origin": "http://localhost:3000", "X-CSRF-Token": "csrf-1"},
    )
    resp = Response()

    anon_client = MagicMock()
    anon_client.auth.refresh_session.return_value = SimpleNamespace(
        session=SimpleNamespace(access_token="fresh-jwt")
    )

    with (
        patch("app.api.routes.auth._revoke_token_server_side", side_effect=[False, True]) as revoke_mock,
        patch("app.api.routes.auth.create_anon_client", return_value=anon_client),
    ):
        result = await logout(req, resp)

    assert result["success"] is True
    assert revoke_mock.call_args_list[0].args == ("expired-jwt",)
    assert revoke_mock.call_args_list[1].args == ("fresh-jwt",)
    anon_client.auth.refresh_session.assert_called_once_with("valid-refresh")
    assert any("fiq_refresh_token=" in c and "Path=/api/auth" in c for c in resp.headers.getlist("set-cookie"))


def test_project_model_has_no_updated_by_column():
    assert not hasattr(Project, "updated_by")
    project = Project(
        organization_id=uuid4(),
        name="Test Project",
        description="Valid model instantiation",
        created_by=uuid4(),
    )
    assert project.name == "Test Project"


def test_sql_echo_defaults_to_false():
    assert Settings(**BASE_SETTINGS).SQL_ECHO is False


@pytest.mark.asyncio
async def test_active_tenant_context_single_multi_and_unauthorized():
    user = SimpleNamespace(id=uuid4())
    org_a = uuid4()
    org_b = uuid4()
    mem_a = SimpleNamespace(organization_id=org_a, user_id=user.id, role="owner")
    mem_b = SimpleNamespace(organization_id=org_b, user_id=user.id, role="owner")

    # Single org default
    db_single = MagicMock()
    r_single = MagicMock()
    r_single.all.return_value = [(mem_a, SimpleNamespace(id=org_a))]
    db_single.execute = AsyncMock(return_value=r_single)
    ctx = await get_active_tenant_context(user=user, x_organization_id=None, db=db_single)
    assert ctx.membership.organization_id == org_a

    # Multi org without header -> 400
    db_multi = MagicMock()
    r_multi = MagicMock()
    r_multi.all.return_value = [
        (mem_a, SimpleNamespace(id=org_a)),
        (mem_b, SimpleNamespace(id=org_b)),
    ]
    db_multi.execute = AsyncMock(return_value=r_multi)
    with pytest.raises(HTTPException) as exc_info:
        await get_active_tenant_context(user=user, x_organization_id=None, db=db_multi)
    assert exc_info.value.status_code == 400

    # Multi org with valid header -> allowed
    db_ok = MagicMock()
    r_ok = MagicMock()
    r_ok.scalar_one_or_none.return_value = mem_b
    db_ok.execute = AsyncMock(return_value=r_ok)
    ctx_b = await get_active_tenant_context(user=user, x_organization_id=org_b, db=db_ok)
    assert ctx_b.membership.organization_id == org_b

    # Unauthorized org ID -> 403
    db_denied = MagicMock()
    r_denied = MagicMock()
    r_denied.scalar_one_or_none.return_value = None
    db_denied.execute = AsyncMock(return_value=r_denied)
    with pytest.raises(HTTPException) as exc_info:
        await get_active_tenant_context(user=user, x_organization_id=uuid4(), db=db_denied)
    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_project_crud_and_cross_tenant_isolation():
    org_id = uuid4()
    user_id = uuid4()
    ctx = ActiveTenantContext(
        user=SimpleNamespace(id=user_id),
        membership=SimpleNamespace(organization_id=org_id, user_id=user_id, role="owner"),
    )

    # Create
    created_id = uuid4()
    db = MagicMock()
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()

    async def _refresh(obj):
        obj.id = created_id

    db.refresh = _refresh
    from unittest.mock import patch as _patch
    with _patch("app.services.project_service.BillingService.check_project_quota", new=AsyncMock()):
        created = await create_project(ProjectCreate(name="Alpha", description="Initial"), ctx=ctx, db=db)
    assert created.id == created_id
    assert created.organization_id == org_id
    assert created.name == "Alpha"

    # List
    proj_obj = Project(id=created_id, organization_id=org_id, name="Alpha", description="Initial", created_by=user_id)
    list_res = MagicMock()
    list_res.scalars.return_value.all.return_value = [proj_obj]
    db.execute = AsyncMock(return_value=list_res)
    listed = await get_projects(ctx=ctx, db=db)
    assert len(listed) == 1 and listed[0].id == created_id

    # Cross-tenant get -> 404
    none_res = MagicMock()
    none_res.scalar_one_or_none.return_value = None
    db.execute = AsyncMock(return_value=none_res)
    with pytest.raises(HTTPException) as exc_info:
        await get_project(uuid4(), ctx=ctx, db=db)
    assert exc_info.value.status_code == 404

    # Update (partial + clearing description)
    found_res = MagicMock()
    found_res.scalar_one_or_none.return_value = proj_obj
    db.execute = AsyncMock(return_value=found_res)
    updated = await update_project(created_id, ProjectUpdate(description=None), ctx=ctx, db=db)
    assert updated.description is None
    assert updated.name == "Alpha"

    # Delete
    db.delete = AsyncMock()
    deleted = await delete_project(created_id, ctx=ctx, db=db)
    assert deleted["success"] is True
    db.delete.assert_awaited_once_with(proj_obj)


def test_collection_routes_accept_with_and_without_trailing_slash_no_307():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    for path in ("/projects", "/projects/", "/organizations", "/organizations/"):
        resp_get = client.get(path, follow_redirects=False)
        assert resp_get.status_code != 307, f"GET {path} returned unexpected 307"
        assert resp_get.status_code == 401

        resp_post = client.post(path, json={"name": "Test"}, follow_redirects=False)
        assert resp_post.status_code != 307, f"POST {path} returned unexpected 307"
        assert resp_post.status_code in (401, 403)

