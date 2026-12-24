"""phase0 security hardening

Revision ID: 20261224_0001
Revises: 124a86f0e9e8
Create Date: 2026-12-24 18:50:00.000000

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20261224_0001"
down_revision: Union[str, Sequence[str], None] = "124a86f0e9e8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

UPDATED_AT_TABLES = ("users", "organizations", "projects", "documents")


def upgrade() -> None:
    """Lock down alembic_version, revoke anon table grants, and maintain updated_at triggers."""
    op.execute("CREATE SCHEMA IF NOT EXISTS private;")

    # Enable RLS on alembic_version so PostgREST never exposes migration state.
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM information_schema.tables
                WHERE table_schema = 'public' AND table_name = 'alembic_version'
            ) THEN
                ALTER TABLE public.alembic_version ENABLE ROW LEVEL SECURITY;
            END IF;
        END $$;
        """
    )

    # Revoke unnecessary PostgREST grants from anon/authenticated roles when running on Supabase.
    op.execute(
        """
        DO $$
        DECLARE
            tbl text;
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                IF EXISTS (
                    SELECT 1 FROM information_schema.tables
                    WHERE table_schema = 'public' AND table_name = 'alembic_version'
                ) THEN
                    REVOKE ALL ON TABLE public.alembic_version FROM anon;
                END IF;

                FOR tbl IN
                    SELECT unnest(ARRAY[
                        'analysis_runs',
                        'document_import_jobs',
                        'documents',
                        'feedback_analyses',
                        'feedback_records',
                        'organization_members',
                        'organizations',
                        'project_analysis_summaries',
                        'projects',
                        'recommendation_evidence',
                        'recommendations',
                        'users'
                    ])
                LOOP
                    EXECUTE format('REVOKE ALL ON TABLE public.%I FROM anon', tbl);
                END LOOP;
            END IF;

            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                IF EXISTS (
                    SELECT 1 FROM information_schema.tables
                    WHERE table_schema = 'public' AND table_name = 'alembic_version'
                ) THEN
                    REVOKE ALL ON TABLE public.alembic_version FROM authenticated;
                END IF;
            END IF;
        END $$;
        """
    )

    # Add reusable updated_at trigger function and attach to mutable tables.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION private.set_updated_at()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path TO ''
        AS $$
        BEGIN
            NEW.updated_at = now();
            RETURN NEW;
        END;
        $$;
        """
    )

    for table in UPDATED_AT_TABLES:
        op.execute(
            f"""
            DROP TRIGGER IF EXISTS trg_{table}_set_updated_at ON public.{table};
            CREATE TRIGGER trg_{table}_set_updated_at
                BEFORE UPDATE ON public.{table}
                FOR EACH ROW
                EXECUTE FUNCTION private.set_updated_at();
            """
        )


def downgrade() -> None:
    """Remove updated_at triggers and disable RLS on alembic_version."""
    for table in UPDATED_AT_TABLES:
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_set_updated_at ON public.{table};")

    op.execute("DROP FUNCTION IF EXISTS private.set_updated_at();")

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM information_schema.tables
                WHERE table_schema = 'public' AND table_name = 'alembic_version'
            ) THEN
                ALTER TABLE public.alembic_version DISABLE ROW LEVEL SECURITY;
            END IF;
        END $$;
        """
    )
