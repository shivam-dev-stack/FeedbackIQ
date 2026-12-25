import logging
import re
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_cache import auth_token_cache
from app.core.config import settings
from app.core.database import get_db
from app.core.rate_limit import make_rate_limit_dependency
from app.core.security import (
    clear_auth_cookies,
    set_auth_cookies,
    set_csrf_cookie,
    verify_csrf,
)
from app.core.supabase import create_admin_client, create_anon_client
from app.models.organisation_member import OrganizationMember
from app.models.organization import Organization
from app.models.user import User
from app.schemas.auth import LoginRequest, RegisterRequest, ResendVerificationRequest

logger = logging.getLogger(__name__)

MAX_SLUG_ATTEMPTS = 5
GENERIC_REGISTER_MESSAGE = (
    "If this email can be registered, a verification link has been sent. Please check your inbox."
)


def _generic_register_response() -> dict[str, object]:
    return {
        "success": True,
        "message": GENERIC_REGISTER_MESSAGE,
        "requires_email_verification": True,
    }


def _revoke_token_server_side(access_token: str) -> bool:
    admin_client = create_admin_client()
    try:
        admin_client.auth.admin.sign_out(access_token, scope="global")
        return True
    except TypeError:
        # Older/alternate SDK signatures accept only (jwt,).
        admin_client.auth.admin.sign_out(access_token)
        return True
    except Exception:
        logger.warning("Server-side sign_out with access token failed", exc_info=True)
        return False


def generate_slug(name: str) -> str:
    slug = name.lower().strip()
    slug = re.sub(r"[^a-z0-9]+", "-", slug).strip("-")
    if not slug:
        slug = "org"
    return slug[:140]


async def generate_unique_org_slug(db: AsyncSession, name: str) -> str:
    base_slug = generate_slug(name)
    candidate = base_slug

    for _ in range(MAX_SLUG_ATTEMPTS):
        existing = await db.execute(
            select(Organization.id).where(Organization.slug == candidate)
        )
        if existing.scalar_one_or_none() is None:
            return candidate
        suffix = secrets.token_hex(3)
        candidate = f"{base_slug[:140 - len(suffix) - 1]}-{suffix}"

    return f"{base_slug[:130]}-{secrets.token_hex(6)}"


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


@router.get("/csrf")
async def get_csrf_token(request: Request, response: Response):
    existing = request.cookies.get(settings.CSRF_COOKIE_NAME)
    token = set_csrf_cookie(response, token=existing)
    return {"csrf_token": token}


auth_rate_limit = make_rate_limit_dependency(
    "auth",
    settings.RATE_LIMIT_AUTH_REQUESTS,
    settings.RATE_LIMIT_AUTH_WINDOW_SECONDS,
)


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(auth_rate_limit)],
)
async def register(
    data: RegisterRequest,
    db: AsyncSession = Depends(get_db),
):
    verification_redirect = f"{settings.FRONTEND_URL.rstrip('/')}/verify-email"
    auth_client = create_anon_client()

    try:
        response = auth_client.auth.sign_up({
            "email": data.email,
            "password": data.password,
            "options": {
                "email_redirect_to": verification_redirect,
                "data": {"full_name": data.owner_name},
            },
        })
    except Exception:
        logger.warning("Supabase signup request failed", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to create account with the provided details.",
        )

    auth_user = response.user
    if auth_user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to create account with the provided details.",
        )

    # Normalize slug regardless of whether the email already exists to keep request handling uniform.
    _ = generate_slug(data.organization_name)

    # When email confirmation is enabled and the email already exists, Supabase returns
    # an obfuscated user with an empty identities list to prevent account enumeration.
    # Always return the exact same response shape (no user_id) for new and existing emails.
    identities = getattr(auth_user, "identities", None)
    if isinstance(identities, list) and len(identities) == 0:
        return _generic_register_response()

    try:
        user = User(
            auth_user_id=auth_user.id,
            full_name=data.owner_name,
        )
        db.add(user)
        await db.flush()

        org_slug = await generate_unique_org_slug(db, data.organization_name)
        organization = Organization(
            name=data.organization_name,
            slug=org_slug,
        )
        db.add(organization)
        await db.flush()

        membership = OrganizationMember(
            organization_id=organization.id,
            user_id=user.id,
            role="owner",
        )
        db.add(membership)

        await db.commit()

    except IntegrityError:
        await db.rollback()
        _cleanup_orphaned_auth_user(str(auth_user.id))
        logger.warning("Registration database integrity error", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Unable to complete registration. Please try again.",
        )
    except Exception:
        await db.rollback()
        _cleanup_orphaned_auth_user(str(auth_user.id))
        logger.exception("Registration database transaction failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Account creation failed. Please try again later.",
        )

    return _generic_register_response()


def _cleanup_orphaned_auth_user(auth_user_id: str) -> None:
    try:
        admin_client = create_admin_client()
        admin_client.auth.admin.delete_user(auth_user_id)
    except Exception:
        logger.error(
            "Failed to clean up orphaned Supabase auth user %s after DB rollback",
            auth_user_id,
            exc_info=True,
        )


@router.post("/login", dependencies=[Depends(auth_rate_limit)])
async def login(data: LoginRequest, response: Response):
    auth_client = create_anon_client()

    try:
        auth_response = auth_client.auth.sign_in_with_password({
            "email": data.email,
            "password": data.password,
        })
    except Exception as exc:
        error_code = str(getattr(exc, "code", "") or "").lower()
        message = str(exc).lower()
        if error_code == "email_not_confirmed" or "email not confirmed" in message:
            clear_auth_cookies(response)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Please verify your email address before signing in.",
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if auth_response.session is None or auth_response.user is None:
        clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not getattr(auth_response.user, "email_confirmed_at", None):
        clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Please verify your email address before signing in.",
        )

    set_auth_cookies(
        response=response,
        access_token=auth_response.session.access_token,
        refresh_token=auth_response.session.refresh_token,
        expires_in=getattr(auth_response.session, "expires_in", None),
    )
    auth_token_cache.set(auth_response.session.access_token, auth_response.user)

    return {
        "success": True,
        "message": "Login successful",
        "user": {
            "id": str(auth_response.user.id),
            "email": auth_response.user.email,
            "email_verified": True,
        },
    }


@router.post("/refresh", dependencies=[Depends(verify_csrf)])
async def refresh_session(request: Request, response: Response):
    refresh_token = request.cookies.get(settings.REFRESH_TOKEN_COOKIE_NAME)
    if not refresh_token:
        clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token missing",
        )

    auth_client = create_anon_client()
    try:
        auth_response = auth_client.auth.refresh_session(refresh_token)
    except Exception:
        clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        )

    if auth_response.session is None or auth_response.user is None:
        clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        )

    if not getattr(auth_response.user, "email_confirmed_at", None):
        clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Please verify your email address before signing in.",
        )

    old_access_token = request.cookies.get(settings.ACCESS_TOKEN_COOKIE_NAME)
    auth_token_cache.invalidate(old_access_token)
    set_auth_cookies(
        response=response,
        access_token=auth_response.session.access_token,
        refresh_token=auth_response.session.refresh_token,
        expires_in=getattr(auth_response.session, "expires_in", None),
    )
    auth_token_cache.set(auth_response.session.access_token, auth_response.user)

    return {
        "success": True,
        "message": "Session refreshed",
    }


@router.post("/resend-verification", dependencies=[Depends(auth_rate_limit)])
async def resend_verification(data: ResendVerificationRequest):
    verification_redirect = f"{settings.FRONTEND_URL.rstrip('/')}/verify-email"
    auth_client = create_anon_client()

    try:
        auth_client.auth.resend({
            "type": "signup",
            "email": data.email,
            "options": {"email_redirect_to": verification_redirect},
        })
    except Exception:
        logger.warning("Resend verification request failed", exc_info=True)

    # Always return the same response to avoid email enumeration.
    return {
        "success": True,
        "message": "If an unverified account exists for that email, a verification link has been sent.",
    }


@router.post("/logout", dependencies=[Depends(verify_csrf)])
async def logout(
    request: Request,
    response: Response,
):
    revoked = False
    try:
        auth_header = request.headers.get("Authorization", "")
        access_token: str | None = None
        if auth_header.lower().startswith("bearer "):
            access_token = auth_header[7:].strip() or None
        else:
            access_token = request.cookies.get(settings.ACCESS_TOKEN_COOKIE_NAME)

        refresh_token = request.cookies.get(settings.REFRESH_TOKEN_COOKIE_NAME)

        if access_token:
            auth_token_cache.invalidate(access_token)
            revoked = _revoke_token_server_side(access_token)

        # If the access token is missing or already expired, exchange the refresh token to obtain
        # an active JWT bound to that session and revoke it server-side so the refresh token dies too.
        if not revoked and refresh_token:
            try:
                auth_client = create_anon_client()
                refreshed = auth_client.auth.refresh_session(refresh_token)
                fresh_session = getattr(refreshed, "session", None)
                if fresh_session and getattr(fresh_session, "access_token", None):
                    revoked = _revoke_token_server_side(fresh_session.access_token)
            except Exception:
                logger.warning(
                    "Unable to exchange refresh token for logout revocation; clearing local cookies",
                    exc_info=True,
                )
    except Exception:
        logger.warning("Supabase sign-out failed; clearing local cookies anyway", exc_info=True)
    finally:
        clear_auth_cookies(response)

    return {
        "success": True,
        "message": "Logout successful",
    }