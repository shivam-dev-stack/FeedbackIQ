"""phase2 feedback ingestion and standalone feedback records

Revision ID: 20261224_0004
Revises: 20261224_0003
Create Date: 2026-12-24 19:48:00.000000

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20261224_0004"
down_revision: Union[str, Sequence[str], None] = "20261224_0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Allow standalone manual/API feedback, add dedupe hash, immutability trigger, and direct RLS."""
    op.execute(
        """
        ALTER TABLE public.feedback_records
            ALTER COLUMN document_id DROP NOT NULL,
            ALTER COLUMN row_number DROP NOT NULL,
            ADD COLUMN IF NOT EXISTS organization_id uuid REFERENCES public.organizations(id) ON DELETE CASCADE,
            ADD COLUMN IF NOT EXISTS project_id uuid REFERENCES public.projects(id) ON DELETE CASCADE,
            ADD COLUMN IF NOT EXISTS source_type character varying(20) DEFAULT 'document'::character varying NOT NULL,
            ADD COLUMN IF NOT EXISTS content_hash character varying(64),
            ADD COLUMN IF NOT EXISTS created_by uuid REFERENCES public.users(id) ON DELETE SET NULL;

        -- Backfill existing document-linked feedback rows before setting NOT NULL.
        UPDATE public.feedback_records fr
        SET project_id = d.project_id,
            organization_id = p.organization_id
        FROM public.documents d
        JOIN public.projects p ON p.id = d.project_id
        WHERE fr.document_id = d.id
          AND (fr.project_id IS NULL OR fr.organization_id IS NULL);

        ALTER TABLE public.feedback_records
            ALTER COLUMN organization_id SET NOT NULL,
            ALTER COLUMN project_id SET NOT NULL;

        ALTER TABLE public.feedback_records
            DROP CONSTRAINT IF EXISTS feedback_records_source_type_check;
        ALTER TABLE public.feedback_records
            ADD CONSTRAINT feedback_records_source_type_check
            CHECK ((source_type)::text = ANY (ARRAY['document'::text, 'manual'::text, 'api'::text]));

        CREATE INDEX IF NOT EXISTS idx_feedback_records_organization_id
            ON public.feedback_records USING btree (organization_id);
        CREATE INDEX IF NOT EXISTS idx_feedback_records_project_id
            ON public.feedback_records USING btree (project_id);
        CREATE INDEX IF NOT EXISTS idx_feedback_records_source_type
            ON public.feedback_records USING btree (source_type);
        CREATE INDEX IF NOT EXISTS idx_feedback_records_project_created_at
            ON public.feedback_records USING btree (project_id, created_at DESC);
        CREATE UNIQUE INDEX IF NOT EXISTS uq_feedback_records_project_content_hash
            ON public.feedback_records USING btree (project_id, content_hash)
            WHERE content_hash IS NOT NULL;

        CREATE INDEX IF NOT EXISTS idx_documents_project_checksum
            ON public.documents USING btree (project_id, checksum)
            WHERE checksum IS NOT NULL;
        """
    )

    # Protect immutability of raw feedback records at the database layer.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION private.prevent_raw_feedback_mutation()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path TO ''
        AS $$
        BEGIN
            IF NEW.feedback_text IS DISTINCT FROM OLD.feedback_text
               OR NEW.source_type IS DISTINCT FROM OLD.source_type
               OR NEW.project_id IS DISTINCT FROM OLD.project_id
               OR NEW.organization_id IS DISTINCT FROM OLD.organization_id THEN
                RAISE EXCEPTION 'Raw feedback records are immutable and cannot be modified';
            END IF;
            RETURN NEW;
        END;
        $$;

        DROP TRIGGER IF EXISTS trg_feedback_records_immutable ON public.feedback_records;
        CREATE TRIGGER trg_feedback_records_immutable
            BEFORE UPDATE ON public.feedback_records
            FOR EACH ROW
            EXECUTE FUNCTION private.prevent_raw_feedback_mutation();
        """
    )

    # Update feedback_records and document_import_jobs RLS policies for direct tenant columns.
    op.execute(
        """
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
                DROP POLICY IF EXISTS "Members can view feedback records" ON public.feedback_records;
                CREATE POLICY "Members can view feedback records" ON public.feedback_records
                    FOR SELECT TO authenticated
                    USING ((SELECT private.can_access_project(feedback_records.project_id)));

                DROP POLICY IF EXISTS "Writers can insert feedback records" ON public.feedback_records;
                CREATE POLICY "Writers can insert feedback records" ON public.feedback_records
                    FOR INSERT TO authenticated
                    WITH CHECK (
                        (SELECT private.has_org_role(
                            feedback_records.organization_id,
                            ARRAY['owner'::text, 'admin'::text, 'analyst'::text]
                        ))
                        AND EXISTS (
                            SELECT 1 FROM public.projects p
                            WHERE p.id = feedback_records.project_id
                              AND p.organization_id = feedback_records.organization_id
                        )
                    );

                DROP POLICY IF EXISTS "Admins and owners can delete feedback records" ON public.feedback_records;
                CREATE POLICY "Admins and owners can delete feedback records" ON public.feedback_records
                    FOR DELETE TO authenticated
                    USING ((SELECT private.is_org_admin_or_owner(feedback_records.organization_id)));

                DROP POLICY IF EXISTS "Writers can create import jobs" ON public.document_import_jobs;
                CREATE POLICY "Writers can create import jobs" ON public.document_import_jobs
                    FOR INSERT TO authenticated
                    WITH CHECK (
                        (SELECT private.has_org_role(
                            (
                                SELECT p.organization_id
                                FROM public.documents d
                                JOIN public.projects p ON p.id = d.project_id
                                WHERE d.id = document_import_jobs.document_id
                            ),
                            ARRAY['owner'::text, 'admin'::text, 'analyst'::text]
                        ))
                    );

                DROP POLICY IF EXISTS "Writers can update import jobs" ON public.document_import_jobs;
                CREATE POLICY "Writers can update import jobs" ON public.document_import_jobs
                    FOR UPDATE TO authenticated
                    USING (
                        (SELECT private.has_org_role(
                            (
                                SELECT p.organization_id
                                FROM public.documents d
                                JOIN public.projects p ON p.id = d.project_id
                                WHERE d.id = document_import_jobs.document_id
                            ),
                            ARRAY['owner'::text, 'admin'::text, 'analyst'::text]
                        ))
                    )
                    WITH CHECK (
                        (SELECT private.has_org_role(
                            (
                                SELECT p.organization_id
                                FROM public.documents d
                                JOIN public.projects p ON p.id = d.project_id
                                WHERE d.id = document_import_jobs.document_id
                            ),
                            ARRAY['owner'::text, 'admin'::text, 'analyst'::text]
                        ))
                    );
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    """Revert feedback_records ingestion columns and immutability trigger."""
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM information_schema.tables
                WHERE table_schema = 'public' AND table_name = 'feedback_records'
            ) THEN
                DROP POLICY IF EXISTS "Writers can insert feedback records" ON public.feedback_records;
                DROP POLICY IF EXISTS "Admins and owners can delete feedback records" ON public.feedback_records;
                DROP POLICY IF EXISTS "Writers can create import jobs" ON public.document_import_jobs;
                DROP POLICY IF EXISTS "Writers can update import jobs" ON public.document_import_jobs;
            END IF;
            IF EXISTS (
                SELECT 1
                FROM pg_proc p
                JOIN pg_namespace n ON n.oid = p.pronamespace
                WHERE n.nspname = 'auth' AND p.proname = 'uid'
            ) AND EXISTS (
                SELECT 1 FROM pg_roles WHERE rolname = 'authenticated'
            ) THEN
                DROP POLICY IF EXISTS "Members can view feedback records" ON public.feedback_records;
                CREATE POLICY "Members can view feedback records" ON public.feedback_records
                    FOR SELECT TO authenticated
                    USING ((SELECT private.can_access_project((SELECT d.project_id FROM public.documents d WHERE d.id = feedback_records.document_id))));
            END IF;
        END $$;
        """
    )

    op.execute(
        """
        DROP TRIGGER IF EXISTS trg_feedback_records_immutable ON public.feedback_records;
        DROP FUNCTION IF EXISTS private.prevent_raw_feedback_mutation();

        DROP INDEX IF EXISTS public.idx_documents_project_checksum;
        DROP INDEX IF EXISTS public.uq_feedback_records_project_content_hash;
        DROP INDEX IF EXISTS public.idx_feedback_records_project_created_at;
        DROP INDEX IF EXISTS public.idx_feedback_records_source_type;
        DROP INDEX IF EXISTS public.idx_feedback_records_project_id;
        DROP INDEX IF EXISTS public.idx_feedback_records_organization_id;

        ALTER TABLE public.feedback_records
            DROP CONSTRAINT IF EXISTS feedback_records_source_type_check,
            DROP COLUMN IF EXISTS created_by,
            DROP COLUMN IF EXISTS content_hash,
            DROP COLUMN IF EXISTS source_type,
            DROP COLUMN IF EXISTS project_id,
            DROP COLUMN IF EXISTS organization_id;

        ALTER TABLE public.feedback_records
            ALTER COLUMN row_number SET NOT NULL,
            ALTER COLUMN document_id SET NOT NULL;
        """
    )
