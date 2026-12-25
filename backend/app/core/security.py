import hmac
import logging
import secrets
from typing import Literal
from urllib.parse import urlparse

from fastapi import Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt

from app.core.auth_cache import auth_token_cache
from app.core.config import settings
from app.core.supabase import create_anon_client

logger = logging.getLogger(__name__)

# auto_error=False allows falling back to HttpOnly session cookies when no Bearer header is sent.
bearer_scheme = HTTPBearer(auto_error=False)

UNSAFE_HTTP_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def set_csrf_cookie(response: Response, token: str | None = None) -> str:
    csrf_token = token or generate_csrf_token()
    response.set_cookie(
        key=settings.CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,  # Readable by frontend JS for double-submit CSRF header.
        secure=settings.cookie_secure_effective,
        samesite=settings.COOKIE_SAMESITE,
        path="/",
        domain=settings.COOKIE_DOMAIN,
        max_age=settings.REFRESH_TOKEN_MAX_AGE_SECONDS,
    )
    return csrf_token


def set_auth_cookies(
    response: Response,
    access_token: str,
    refresh_token: str,
    expires_in: int | None = None,
) -> str:
    access_max_age = (
        int(expires_in)
        if expires_in and expires_in > 0
        else settings.ACCESS_TOKEN_MAX_AGE_SECONDS
    )
    response.set_cookie(
        key=settings.ACCESS_TOKEN_COOKIE_NAME,
        value=access_token,
        httponly=True,
        secure=settings.cookie_secure_effective,
        samesite=settings.COOKIE_SAMESITE,
        path="/",
        domain=settings.COOKIE_DOMAIN,
        max_age=access_max_age,
    )
    response.set_cookie(
        key=settings.REFRESH_TOKEN_COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        secure=settings.cookie_secure_effective,
        samesite=settings.COOKIE_SAMESITE,
        path=settings.REFRESH_TOKEN_COOKIE_PATH,
        domain=settings.COOKIE_DOMAIN,
        max_age=settings.REFRESH_TOKEN_MAX_AGE_SECONDS,
    )
    return set_csrf_cookie(response)


def clear_auth_cookies(response: Response) -> None:
    cookie_specs = [
        (settings.ACCESS_TOKEN_COOKIE_NAME, "/"),
        (settings.REFRESH_TOKEN_COOKIE_NAME, settings.REFRESH_TOKEN_COOKIE_PATH),
        (settings.CSRF_COOKIE_NAME, "/"),
    ]
    # Also clear any legacy path="/" refresh cookie from earlier dev builds.
    if settings.REFRESH_TOKEN_COOKIE_PATH != "/":
        cookie_specs.append((settings.REFRESH_TOKEN_COOKIE_NAME, "/"))

    for name, path in cookie_specs:
        response.delete_cookie(
            key=name,
            path=path,
            domain=settings.COOKIE_DOMAIN,
            secure=settings.cookie_secure_effective,
            samesite=settings.COOKIE_SAMESITE,
        )


def _extract_token_with_source(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None,
) -> tuple[str, Literal["bearer", "cookie"]]:
    if credentials is not None:
        if credentials.scheme.lower() != "bearer":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication scheme",
            )
        return credentials.credentials, "bearer"

    cookie_token = request.cookies.get(settings.ACCESS_TOKEN_COOKIE_NAME)
    if cookie_token:
        return cookie_token, "cookie"

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required",
    )


def _extract_request_origin(request: Request) -> str | None:
    origin = request.headers.get("Origin")
    if origin:
        parsed = urlparse(origin.strip())
        if parsed.scheme and parsed.netloc:
            return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"
        return origin.strip().rstrip("/").lower()

    referer = request.headers.get("Referer")
    if referer:
        parsed = urlparse(referer.strip())
        if parsed.scheme and parsed.netloc:
            return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"

    return None


def verify_csrf(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> None:
    """Enforce Origin + double-submit CSRF validation for cookie-authenticated mutations."""
    if request.method.upper() not in UNSAFE_HTTP_METHODS:
        return

    # Requests using an explicit Authorization: Bearer header are not vulnerable to CSRF.
    if credentials is not None and credentials.scheme.lower() == "bearer":
        return

    has_auth_cookie = bool(
        request.cookies.get(settings.ACCESS_TOKEN_COOKIE_NAME)
        or request.cookies.get(settings.REFRESH_TOKEN_COOKIE_NAME)
    )
    if not has_auth_cookie:
        return

    request_origin = _extract_request_origin(request)
    if request_origin is not None and request_origin not in settings.allowed_request_origins:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Origin validation failed",
        )

    csrf_cookie = request.cookies.get(settings.CSRF_COOKIE_NAME)
    csrf_header = request.headers.get(settings.CSRF_HEADER_NAME)

    if not csrf_cookie or not csrf_header or not hmac.compare_digest(csrf_cookie, csrf_header):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF validation failed",
        )


def get_access_token(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> str:
    token, _ = _extract_token_with_source(request, credentials)
    return token


def get_current_user(
    token: str = Depends(get_access_token),
):
    cached = auth_token_cache.get(token)
    if cached is not None:
        return cached

    try:
        jwks_user = auth_token_cache.verify_via_jwks(token)
        if jwks_user is not None:
            return jwks_user
    except jwt.PyJWTError:
        logger.warning("JWKS token verification failed", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )
    except Exception:
        # Network/JWKS endpoint hiccup: fall back to Supabase Auth API.
        logger.warning("JWKS lookup unavailable; falling back to Auth API", exc_info=True)

    try:
        client = create_anon_client()
        response = client.auth.get_user(token)

        if response.user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired token",
            )

        if not getattr(response.user, "email_confirmed_at", None):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Please verify your email address before accessing this resource",
            )

        auth_token_cache.set(token, response.user)
        return response.user

    except HTTPException:
        raise

    except Exception:
        logger.warning("Token verification failed", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )