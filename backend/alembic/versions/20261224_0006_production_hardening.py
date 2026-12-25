"""phase5 production hardening audit logs and retention policies

Revision ID: 20261224_0006
Revises: 20261224_0005
Create Date: 2026-12-25 08:16:00.000000

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20261224_0006"
down_revision: Union[str, Sequence[str], None] = "20261224_0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create audit_logs and organization_retention_policies tables with RLS."""
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS public.audit_logs (
            id uuid DEFAULT gen_random_uuid() NOT NULL PRIMARY KEY,
            organization_id uuid NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
            actor_user_id uuid REFERENCES public.users(id) ON DELETE SET NULL,
            action character varying(100) NOT NULL,
            resource_type character varying(60) NOT NULL,
            resource_id character varying(100),
            metadata jsonb DEFAULT '{}'::jsonb NOT NULL,
            ip_address character varying(64),
            request_id character varying(64),
            created_at timestamp with time zone DEFAULT now() NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_audit_logs_org_created_at
            ON public.audit_logs USING btree (organization_id, created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_audit_logs_action
            ON public.audit_logs USING btree (action);

        CREATE TABLE IF NOT EXISTS public.organization_retention_policies (
            organization_id uuid NOT NULL PRIMARY KEY REFERENCES public.organizations(id) ON DELETE CASCADE,
            feedback_retention_days integer,
            delete_raw_files_after_import boolean DEFAULT false NOT NULL,
            updated_by uuid REFERENCES public.users(id) ON DELETE SET NULL,
            created_at timestamp with time zone DEFAULT now() NOT NULL,
            updated_at timestamp with time zone DEFAULT now() NOT NULL,
            CONSTRAINT org_retention_days_positive_check
                CHECK (feedback_retention_days IS NULL OR feedback_retention_days >= 1)
        );

        DROP TRIGGER IF EXISTS trg_org_retention_policies_set_updated_at ON public.organization_retention_policies;
        CREATE TRIGGER trg_org_retention_policies_set_updated_at
            BEFORE UPDATE ON public.organization_retention_policies
            FOR EACH ROW
            EXECUTE FUNCTION private.set_updated_at();

        ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.organization_retention_policies ENABLE ROW LEVEL SECURITY;

        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM pg_proc p
                JOIN pg_namespace n ON n.oid = p.pronamespace
                WHERE n.nspname = 'auth' AND p.proname = 'uid'
            ) AND EXISTS (
                SELECT 1 FROM pg_roles WHERE rolname = 'authenticated'
            ) THEN
                DROP POLICY IF EXISTS "Admins and owners can view audit logs" ON public.audit_logs;
                CREATE POLICY "Admins and owners can view audit logs" ON public.audit_logs
                    FOR SELECT TO authenticated
                    USING ((SELECT private.is_org_admin_or_owner(audit_logs.organization_id)));

                DROP POLICY IF EXISTS "Members can view retention policy" ON public.organization_retention_policies;
                CREATE POLICY "Members can view retention policy" ON public.organization_retention_policies
                    FOR SELECT TO authenticated
                    USING ((SELECT private.is_org_member(organization_retention_policies.organization_id)));

                DROP POLICY IF EXISTS "Admins and owners can manage retention policy" ON public.organization_retention_policies;
                CREATE POLICY "Admins and owners can manage retention policy" ON public.organization_retention_policies
                    FOR ALL TO authenticated
                    USING ((SELECT private.is_org_admin_or_owner(organization_retention_policies.organization_id)))
                    WITH CHECK ((SELECT private.is_org_admin_or_owner(organization_retention_policies.organization_id)));
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    """Drop audit_logs and organization_retention_policies tables."""
    op.execute(
        """
        DROP TRIGGER IF EXISTS trg_org_retention_policies_set_updated_at ON public.organization_retention_policies;
        DROP TABLE IF EXISTS public.organization_retention_policies;
        DROP INDEX IF EXISTS public.idx_audit_logs_action;
        DROP INDEX IF EXISTS public.idx_audit_logs_org_created_at;
        DROP TABLE IF EXISTS public.audit_logs;
        """
    )
