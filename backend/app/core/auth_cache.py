import hashlib
import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Any

import jwt
from jwt import PyJWKClient

from app.core.config import settings

logger = logging.getLogger(__name__)

ASYMMETRIC_JWT_ALGS = frozenset({"RS256", "RS384", "RS512", "ES256", "ES384", "ES512", "EdDSA"})


@dataclass(frozen=True)
class VerifiedAuthUser:
    """Lightweight user object matching the attributes read from Supabase auth.get_user()."""

    id: str
    email: str | None = None
    email_confirmed_at: str | None = None
    user_metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class _CacheEntry:
    user: VerifiedAuthUser
    expires_at_monotonic: float


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _extract_jwt_exp(token: str) -> float | None:
    """Read the exp claim without trusting it for authentication (used only to cap cache TTL)."""
    if token.count(".") != 2:
        return None
    try:
        payload = jwt.decode(
            token,
            options={"verify_signature": False, "verify_exp": False, "verify_aud": False},
        )
        exp = payload.get("exp")
        if isinstance(exp, (int, float)):
            return float(exp)
    except Exception:
        return None
    return None


class AuthTokenCache:
    """Thread-safe, bounded, short-TTL in-process cache keyed by SHA-256 token digest."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._entries: dict[str, _CacheEntry] = {}
        self._jwk_client: PyJWKClient | None = None
        self._jwk_url: str | None = None

    def get(self, token: str) -> VerifiedAuthUser | None:
        if settings.AUTH_USER_CACHE_TTL_SECONDS <= 0:
            return None
        key = _hash_token(token)
        now = time.monotonic()
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return None
            if now >= entry.expires_at_monotonic:
                self._entries.pop(key, None)
                return None
            return entry.user

    def set(self, token: str, user: Any, *, exp_unix: float | None = None) -> None:
        ttl = settings.AUTH_USER_CACHE_TTL_SECONDS
        if ttl <= 0:
            return

        # Never cache unverified users.
        confirmed_at = getattr(user, "email_confirmed_at", None)
        if not confirmed_at:
            return

        token_exp = exp_unix if exp_unix is not None else _extract_jwt_exp(token)
        if token_exp is not None:
            remaining = token_exp - time.time()
            if remaining <= 0:
                return
            ttl = min(ttl, remaining)

        normalized = (
            user
            if isinstance(user, VerifiedAuthUser)
            else VerifiedAuthUser(
                id=str(user.id),
                email=getattr(user, "email", None),
                email_confirmed_at=str(confirmed_at),
                user_metadata=dict(getattr(user, "user_metadata", None) or {}),
            )
        )

        key = _hash_token(token)
        now = time.monotonic()
        with self._lock:
            max_size = max(1, settings.AUTH_USER_CACHE_MAX_SIZE)
            if len(self._entries) >= max_size and key not in self._entries:
                expired_keys = [
                    k for k, v in self._entries.items() if now >= v.expires_at_monotonic
                ]
                for k in expired_keys:
                    self._entries.pop(k, None)
                while len(self._entries) >= max_size:
                    oldest_key = next(iter(self._entries))
                    self._entries.pop(oldest_key, None)
            self._entries[key] = _CacheEntry(
                user=normalized,
                expires_at_monotonic=now + ttl,
            )

    def invalidate(self, token: str | None) -> None:
        if not token:
            return
        key = _hash_token(token)
        with self._lock:
            self._entries.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

    def _get_jwk_client(self) -> PyJWKClient:
        jwks_url = f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1/.well-known/jwks.json"
        if self._jwk_client is None or self._jwk_url != jwks_url:
            self._jwk_url = jwks_url
            self._jwk_client = PyJWKClient(
                jwks_url,
                cache_jwk_set=True,
                lifespan=max(30, settings.AUTH_JWKS_CACHE_SECONDS),
                timeout=5,
            )
        return self._jwk_client

    def verify_via_jwks(self, token: str) -> VerifiedAuthUser | None:
        """Verify an asymmetric Supabase JWT locally via JWKS if it carries email_confirmed_at.

        Returns None when JWKS is disabled, the token uses a symmetric alg (HS256), or the
        JWT does not explicitly include email_confirmed_at (caller then falls back to Auth API).
        Raises jwt.PyJWTError on invalid/expired signatures for asymmetric JWTs.
        """
        if not settings.AUTH_JWKS_ENABLED or token.count(".") != 2:
            return None

        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError:
            return None

        alg = str(header.get("alg") or "")
        if alg not in ASYMMETRIC_JWT_ALGS:
            return None

        issuer = f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1"
        signing_key = self._get_jwk_client().get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=[alg],
            audience="authenticated",
            issuer=issuer,
        )

        # Require an explicit authoritative confirmation claim to skip remote get_user().
        confirmed_at = claims.get("email_confirmed_at")
        sub = claims.get("sub")
        if not confirmed_at or not sub:
            return None

        user = VerifiedAuthUser(
            id=str(sub),
            email=claims.get("email"),
            email_confirmed_at=str(confirmed_at),
            user_metadata=dict(claims.get("user_metadata") or {}),
        )
        exp = claims.get("exp")
        self.set(token, user, exp_unix=float(exp) if isinstance(exp, (int, float)) else None)
        return user


auth_token_cache = AuthTokenCache()
