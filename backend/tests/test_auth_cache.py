"""Tests for short-TTL auth verification caching and local JWKS verification."""

import time
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException

from app.core import security
from app.core.auth_cache import AuthTokenCache, auth_token_cache
from app.core.config import settings


@pytest.fixture(autouse=True)
def _clear_global_auth_cache():
    auth_token_cache.clear()
    yield
    auth_token_cache.clear()


def test_auth_cache_hits_and_invalidates():
    cache = AuthTokenCache()
    user = SimpleNamespace(id="u-1", email="a@example.com", email_confirmed_at="2026-01-01T00:00:00Z")
    cache.set("tok-abc", user)

    hit = cache.get("tok-abc")
    assert hit is not None
    assert hit.id == "u-1"
    assert hit.email == "a@example.com"

    cache.invalidate("tok-abc")
    assert cache.get("tok-abc") is None


def test_auth_cache_never_caches_unverified_or_expired_jwt():
    cache = AuthTokenCache()
    unverified = SimpleNamespace(id="u-2", email="b@example.com", email_confirmed_at=None)
    cache.set("tok-unverified", unverified)
    assert cache.get("tok-unverified") is None

    verified = SimpleNamespace(id="u-3", email="c@example.com", email_confirmed_at="2026-01-01T00:00:00Z")
    expired_jwt = jwt.encode({"sub": "u-3", "exp": int(time.time()) - 10}, "secret", algorithm="HS256")
    cache.set(expired_jwt, verified)
    assert cache.get(expired_jwt) is None


def test_auth_cache_caps_ttl_to_jwt_exp(monkeypatch):
    cache = AuthTokenCache()
    monkeypatch.setattr(settings, "AUTH_USER_CACHE_TTL_SECONDS", 60)
    verified = SimpleNamespace(id="u-4", email="d@example.com", email_confirmed_at="2026-01-01T00:00:00Z")
    short_jwt = jwt.encode({"sub": "u-4", "exp": int(time.time()) + 1}, "secret", algorithm="HS256")
    cache.set(short_jwt, verified)
    assert cache.get(short_jwt) is not None
    time.sleep(1.05)
    assert cache.get(short_jwt) is None


def test_get_current_user_caches_verified_supabase_lookup():
    verified_user = SimpleNamespace(
        id="u-cache-test",
        email="cached@example.com",
        email_confirmed_at="2026-01-01T00:00:00Z",
        user_metadata={"full_name": "Cache Tester"},
    )
    fake_client = MagicMock()
    fake_client.auth.get_user.return_value = SimpleNamespace(user=verified_user)

    with patch.object(security, "create_anon_client", return_value=fake_client):
        first = security.get_current_user(token="opaque-valid-token-1")
        second = security.get_current_user(token="opaque-valid-token-1")

    assert first.id == "u-cache-test"
    assert second.id == "u-cache-test"
    assert fake_client.auth.get_user.call_count == 1


def test_get_current_user_does_not_cache_unverified_user():
    unverified_user = SimpleNamespace(id="u-no-verify", email="x@example.com", email_confirmed_at=None)
    fake_client = MagicMock()
    fake_client.auth.get_user.return_value = SimpleNamespace(user=unverified_user)

    with patch.object(security, "create_anon_client", return_value=fake_client):
        with pytest.raises(HTTPException) as exc1:
            security.get_current_user(token="opaque-unverified-token")
        with pytest.raises(HTTPException) as exc2:
            security.get_current_user(token="opaque-unverified-token")

    assert exc1.value.status_code == 403
    assert exc2.value.status_code == 403
    assert fake_client.auth.get_user.call_count == 2


def test_jwks_verifies_asymmetric_jwt_and_rejects_bad_signature(monkeypatch):
    cache = AuthTokenCache()
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()
    wrong_key = rsa.generate_private_key(public_exponent=65537, key_size=2048).public_key()

    issuer = f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1"
    monkeypatch.setattr(settings, "AUTH_JWKS_ENABLED", True)

    valid_jwt = jwt.encode(
        {
            "sub": "u-jwks-1",
            "email": "jwks@example.com",
            "aud": "authenticated",
            "iss": issuer,
            "email_confirmed_at": "2026-01-01T00:00:00Z",
            "exp": int(time.time()) + 300,
        },
        private_key,
        algorithm="RS256",
    )

    # Without email_confirmed_at -> returns None so caller falls back to Auth API
    no_confirm_jwt = jwt.encode(
        {
            "sub": "u-jwks-2",
            "email": "noconfirm@example.com",
            "aud": "authenticated",
            "iss": issuer,
            "exp": int(time.time()) + 300,
        },
        private_key,
        algorithm="RS256",
    )

    fake_jwk_client = MagicMock()
    fake_jwk_client.get_signing_key_from_jwt.return_value = SimpleNamespace(key=public_key)

    with patch.object(cache, "_get_jwk_client", return_value=fake_jwk_client):
        user = cache.verify_via_jwks(valid_jwt)
        assert user is not None
        assert user.id == "u-jwks-1"
        assert cache.verify_via_jwks(no_confirm_jwt) is None

        # Wrong public key -> raises PyJWTError
        fake_jwk_client.get_signing_key_from_jwt.return_value = SimpleNamespace(key=wrong_key)
        with pytest.raises(jwt.PyJWTError):
            cache.verify_via_jwks(valid_jwt)
