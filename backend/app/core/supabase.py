# app/core/supabase.py

from supabase import Client, create_client
from app.core.config import settings


def create_anon_client() -> Client:
    """Create an isolated anon-scoped Supabase client so auth state is never shared across requests."""
    return create_client(
        settings.SUPABASE_URL,
        settings.SUPABASE_ANON_KEY,
    )


def create_admin_client() -> Client:
    """Create an isolated service-role Supabase client for privileged admin operations only."""
    return create_client(
        settings.SUPABASE_URL,
        settings.SUPABASE_SERVICE_ROLE_KEY,
    )


# Backwards-compatible exports; prefer create_anon_client()/create_admin_client() for request auth flows.
supabase = create_anon_client()
supabase_admin = create_admin_client()

