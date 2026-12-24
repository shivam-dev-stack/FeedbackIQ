"""baseline existing schema

Revision ID: 124a86f0e9e8
Revises:
Create Date: 2026-09-28 13:18:34.719421

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "124a86f0e9e8"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Reproduce the baseline FeedbackIQ schema idempotently for fresh databases."""
    op.execute("CREATE SCHEMA IF NOT EXISTS private;")
    op.execute('CREATE EXTENSION IF NOT EXISTS "pgcrypto";')

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS public.organizations (
            id uuid DEFAULT gen_random_uuid() NOT NULL PRIMARY KEY,
            name character varying(150) NOT NULL,
            slug character varying(150) NOT NULL UNIQUE,
            created_at timestamp with time zone DEFAULT now() NOT NULL,
            updated_at timestamp with time zone DEFAULT now() NOT NULL
        );

        CREATE TABLE IF NOT EXISTS public.users (
            id uuid DEFAULT gen_random_uuid() NOT NULL PRIMARY KEY,
            auth_user_id uuid NOT NULL UNIQUE,
            full_name character varying(150),
            avatar_url text,
            created_at timestamp with time zone DEFAULT now() NOT NULL,
            updated_at timestamp with time zone DEFAULT now() NOT NULL
        );

        CREATE TABLE IF NOT EXISTS public.organization_members (
            id uuid DEFAULT gen_random_uuid() NOT NULL PRIMARY KEY,
            organization_id uuid NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
            user_id uuid NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
            role character varying(20) DEFAULT 'owner'::character varying NOT NULL,
            created_at timestamp with time zone DEFAULT now() NOT NULL,
            CONSTRAINT organization_members_organization_id_user_id_key UNIQUE (organization_id, user_id),
            CONSTRAINT organization_members_role_check CHECK ((role)::text = 'owner'::text)
        );

        CREATE TABLE IF NOT EXISTS public.projects (
            id uuid DEFAULT gen_random_uuid() NOT NULL PRIMARY KEY,
            organization_id uuid NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
            name character varying(150) NOT NULL,
            description text,
            created_by uuid REFERENCES public.users(id) ON DELETE SET NULL,
            created_at timestamp with time zone DEFAULT now() NOT NULL,
            updated_at timestamp with time zone DEFAULT now() NOT NULL
        );

        CREATE TABLE IF NOT EXISTS public.documents (
            id uuid DEFAULT gen_random_uuid() NOT NULL PRIMARY KEY,
            project_id uuid NOT NULL REFERENCES public.projects(id) ON DELETE CASCADE,
            uploaded_by uuid REFERENCES public.users(id) ON DELETE SET NULL,
            name character varying(255) NOT NULL,
            original_filename character varying(255) NOT NULL,
            file_type character varying(20) NOT NULL,
            storage_path text NOT NULL,
            file_size_bytes bigint,
            checksum character varying(128),
            total_records integer DEFAULT 0 NOT NULL,
            processed_records integer DEFAULT 0 NOT NULL,
            failed_records integer DEFAULT 0 NOT NULL,
            status character varying(30) DEFAULT 'uploaded'::character varying NOT NULL,
            created_at timestamp with time zone DEFAULT now() NOT NULL,
            updated_at timestamp with time zone DEFAULT now() NOT NULL,
            CONSTRAINT documents_file_type_check CHECK ((file_type)::text = ANY (ARRAY['csv'::text, 'xlsx'::text, 'xls'::text])),
            CONSTRAINT documents_status_check CHECK ((status)::text = ANY (ARRAY['uploaded'::text, 'validating'::text, 'processing'::text, 'completed'::text, 'partially_completed'::text, 'failed'::text]))
        );

        CREATE TABLE IF NOT EXISTS public.document_import_jobs (
            id uuid DEFAULT gen_random_uuid() NOT NULL PRIMARY KEY,
            document_id uuid NOT NULL REFERENCES public.documents(id) ON DELETE CASCADE,
            requested_by uuid REFERENCES public.users(id) ON DELETE SET NULL,
            status character varying(30) DEFAULT 'queued'::character varying NOT NULL,
            total_rows integer DEFAULT 0 NOT NULL,
            imported_rows integer DEFAULT 0 NOT NULL,
            skipped_rows integer DEFAULT 0 NOT NULL,
            failed_rows integer DEFAULT 0 NOT NULL,
            error_details jsonb DEFAULT '[]'::jsonb NOT NULL,
            attempts integer DEFAULT 0 NOT NULL,
            started_at timestamp with time zone,
            completed_at timestamp with time zone,
            created_at timestamp with time zone DEFAULT now() NOT NULL,
            CONSTRAINT document_import_jobs_status_check CHECK ((status)::text = ANY (ARRAY['queued'::text, 'processing'::text, 'completed'::text, 'partially_completed'::text, 'failed'::text, 'cancelled'::text]))
        );

        CREATE TABLE IF NOT EXISTS public.feedback_records (
            id uuid DEFAULT gen_random_uuid() NOT NULL PRIMARY KEY,
            document_id uuid NOT NULL REFERENCES public.documents(id) ON DELETE CASCADE,
            row_number integer NOT NULL,
            external_id character varying(255),
            feedback_text text NOT NULL,
            customer_id character varying(255),
            customer_name character varying(255),
            rating numeric(3,2),
            feedback_date timestamp with time zone,
            metadata jsonb DEFAULT '{}'::jsonb NOT NULL,
            created_at timestamp with time zone DEFAULT now() NOT NULL,
            CONSTRAINT feedback_records_document_id_row_number_key UNIQUE (document_id, row_number)
        );

        CREATE TABLE IF NOT EXISTS public.analysis_runs (
            id uuid DEFAULT gen_random_uuid() NOT NULL PRIMARY KEY,
            project_id uuid NOT NULL REFERENCES public.projects(id) ON DELETE CASCADE,
            document_id uuid REFERENCES public.documents(id) ON DELETE CASCADE,
            requested_by uuid REFERENCES public.users(id) ON DELETE SET NULL,
            run_type character varying(30) DEFAULT 'document'::character varying NOT NULL,
            model_provider character varying(50),
            model_name character varying(100),
            prompt_version character varying(50),
            total_records integer DEFAULT 0 NOT NULL,
            processed_records integer DEFAULT 0 NOT NULL,
            failed_records integer DEFAULT 0 NOT NULL,
            status character varying(30) DEFAULT 'queued'::character varying NOT NULL,
            error_message text,
            started_at timestamp with time zone,
            completed_at timestamp with time zone,
            created_at timestamp with time zone DEFAULT now() NOT NULL,
            CONSTRAINT analysis_runs_run_type_check CHECK ((run_type)::text = ANY (ARRAY['document'::text, 'project'::text])),
            CONSTRAINT analysis_runs_status_check CHECK ((status)::text = ANY (ARRAY['queued'::text, 'running'::text, 'completed'::text, 'partially_completed'::text, 'failed'::text, 'cancelled'::text]))
        );

        CREATE TABLE IF NOT EXISTS public.feedback_analyses (
            id uuid DEFAULT gen_random_uuid() NOT NULL PRIMARY KEY,
            feedback_record_id uuid NOT NULL REFERENCES public.feedback_records(id) ON DELETE CASCADE,
            analysis_run_id uuid NOT NULL REFERENCES public.analysis_runs(id) ON DELETE CASCADE,
            sentiment character varying(20) NOT NULL,
            sentiment_score numeric(5,4),
            topics jsonb DEFAULT '[]'::jsonb NOT NULL,
            positives jsonb DEFAULT '[]'::jsonb NOT NULL,
            negatives jsonb DEFAULT '[]'::jsonb NOT NULL,
            improvements jsonb DEFAULT '[]'::jsonb NOT NULL,
            suggestions jsonb DEFAULT '[]'::jsonb NOT NULL,
            summary text,
            raw_output jsonb,
            created_at timestamp with time zone DEFAULT now() NOT NULL,
            CONSTRAINT feedback_analyses_feedback_record_id_analysis_run_id_key UNIQUE (feedback_record_id, analysis_run_id),
            CONSTRAINT feedback_analyses_sentiment_check CHECK ((sentiment)::text = ANY (ARRAY['positive'::text, 'negative'::text, 'neutral'::text, 'mixed'::text])),
            CONSTRAINT feedback_analyses_sentiment_score_check CHECK ((sentiment_score IS NULL) OR ((sentiment_score >= 0::numeric) AND (sentiment_score <= 1::numeric)))
        );

        CREATE TABLE IF NOT EXISTS public.project_analysis_summaries (
            id uuid DEFAULT gen_random_uuid() NOT NULL PRIMARY KEY,
            project_id uuid NOT NULL REFERENCES public.projects(id) ON DELETE CASCADE,
            analysis_run_id uuid NOT NULL REFERENCES public.analysis_runs(id) ON DELETE CASCADE,
            total_feedback integer DEFAULT 0 NOT NULL,
            positive_count integer DEFAULT 0 NOT NULL,
            negative_count integer DEFAULT 0 NOT NULL,
            neutral_count integer DEFAULT 0 NOT NULL,
            mixed_count integer DEFAULT 0 NOT NULL,
            average_rating numeric(4,2),
            sentiment_distribution jsonb DEFAULT '{}'::jsonb NOT NULL,
            top_topics jsonb DEFAULT '[]'::jsonb NOT NULL,
            common_positives jsonb DEFAULT '[]'::jsonb NOT NULL,
            common_negatives jsonb DEFAULT '[]'::jsonb NOT NULL,
            improvement_suggestions jsonb DEFAULT '[]'::jsonb NOT NULL,
            executive_summary text,
            created_at timestamp with time zone DEFAULT now() NOT NULL,
            CONSTRAINT project_analysis_summaries_project_id_analysis_run_id_key UNIQUE (project_id, analysis_run_id)
        );

        CREATE TABLE IF NOT EXISTS public.recommendations (
            id uuid DEFAULT gen_random_uuid() NOT NULL PRIMARY KEY,
            project_id uuid NOT NULL REFERENCES public.projects(id) ON DELETE CASCADE,
            analysis_run_id uuid NOT NULL REFERENCES public.analysis_runs(id) ON DELETE CASCADE,
            title character varying(255) NOT NULL,
            description text NOT NULL,
            category character varying(100),
            priority character varying(20),
            status character varying(20) DEFAULT 'open'::character varying NOT NULL,
            created_at timestamp with time zone DEFAULT now() NOT NULL,
            CONSTRAINT recommendations_priority_check CHECK ((priority IS NULL) OR ((priority)::text = ANY (ARRAY['low'::text, 'medium'::text, 'high'::text, 'critical'::text]))),
            CONSTRAINT recommendations_status_check CHECK ((status)::text = ANY (ARRAY['open'::text, 'accepted'::text, 'rejected'::text, 'implemented'::text, 'archived'::text]))
        );

        CREATE TABLE IF NOT EXISTS public.recommendation_evidence (
            id uuid DEFAULT gen_random_uuid() NOT NULL PRIMARY KEY,
            recommendation_id uuid NOT NULL REFERENCES public.recommendations(id) ON DELETE CASCADE,
            feedback_record_id uuid NOT NULL REFERENCES public.feedback_records(id) ON DELETE CASCADE,
            feedback_analysis_id uuid REFERENCES public.feedback_analyses(id) ON DELETE SET NULL,
            evidence_type character varying(20) NOT NULL,
            relevance_score numeric(5,4),
            rationale text,
            created_at timestamp with time zone DEFAULT now() NOT NULL,
            CONSTRAINT recommendation_evidence_recommendation_id_feedback_record_i_key UNIQUE (recommendation_id, feedback_record_id),
            CONSTRAINT recommendation_evidence_evidence_type_check CHECK ((evidence_type)::text = ANY (ARRAY['supporting'::text, 'contradicting'::text, 'contextual'::text])),
            CONSTRAINT recommendation_evidence_relevance_score_check CHECK ((relevance_score IS NULL) OR ((relevance_score >= 0::numeric) AND (relevance_score <= 1::numeric)))
        );
        """
    )

    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_analysis_runs_document_id ON public.analysis_runs USING btree (document_id);
        CREATE INDEX IF NOT EXISTS idx_analysis_runs_project_id ON public.analysis_runs USING btree (project_id);
        CREATE INDEX IF NOT EXISTS idx_analysis_runs_status ON public.analysis_runs USING btree (status);
        CREATE INDEX IF NOT EXISTS idx_documents_project_id ON public.documents USING btree (project_id);
        CREATE INDEX IF NOT EXISTS idx_documents_uploaded_by ON public.documents USING btree (uploaded_by);
        CREATE INDEX IF NOT EXISTS idx_feedback_analyses_record_id ON public.feedback_analyses USING btree (feedback_record_id);
        CREATE INDEX IF NOT EXISTS idx_feedback_analyses_run_id ON public.feedback_analyses USING btree (analysis_run_id);
        CREATE INDEX IF NOT EXISTS idx_feedback_analyses_sentiment ON public.feedback_analyses USING btree (sentiment);
        CREATE INDEX IF NOT EXISTS idx_feedback_records_document_id ON public.feedback_records USING btree (document_id);
        CREATE INDEX IF NOT EXISTS idx_feedback_records_external_id ON public.feedback_records USING btree (external_id);
        CREATE INDEX IF NOT EXISTS idx_import_jobs_document_id ON public.document_import_jobs USING btree (document_id);
        CREATE INDEX IF NOT EXISTS idx_import_jobs_status ON public.document_import_jobs USING btree (status);
        CREATE INDEX IF NOT EXISTS idx_organization_members_organization_id ON public.organization_members USING btree (organization_id);
        CREATE INDEX IF NOT EXISTS idx_organization_members_user_id ON public.organization_members USING btree (user_id);
        CREATE INDEX IF NOT EXISTS idx_project_summaries_analysis_run_id ON public.project_analysis_summaries USING btree (analysis_run_id);
        CREATE INDEX IF NOT EXISTS idx_project_summaries_project_id ON public.project_analysis_summaries USING btree (project_id);
        CREATE INDEX IF NOT EXISTS idx_projects_created_by ON public.projects USING btree (created_by);
        CREATE INDEX IF NOT EXISTS idx_projects_organization_id ON public.projects USING btree (organization_id);
        CREATE INDEX IF NOT EXISTS idx_recommendation_evidence_analysis_id ON public.recommendation_evidence USING btree (feedback_analysis_id);
        CREATE INDEX IF NOT EXISTS idx_recommendation_evidence_feedback_record_id ON public.recommendation_evidence USING btree (feedback_record_id);
        CREATE INDEX IF NOT EXISTS idx_recommendation_evidence_recommendation_id ON public.recommendation_evidence USING btree (recommendation_id);
        CREATE INDEX IF NOT EXISTS idx_recommendations_analysis_run_id ON public.recommendations USING btree (analysis_run_id);
        CREATE INDEX IF NOT EXISTS idx_recommendations_project_id ON public.recommendations USING btree (project_id);
        CREATE INDEX IF NOT EXISTS idx_recommendations_status ON public.recommendations USING btree (status);
        CREATE UNIQUE INDEX IF NOT EXISTS one_owner_per_organization ON public.organization_members USING btree (organization_id) WHERE ((role)::text = 'owner'::text);
        """
    )

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM information_schema.tables
                WHERE table_schema = 'auth' AND table_name = 'users'
            ) AND NOT EXISTS (
                SELECT 1
                FROM pg_constraint
                WHERE conname = 'users_auth_user_id_fkey'
            ) THEN
                ALTER TABLE ONLY public.users
                    ADD CONSTRAINT users_auth_user_id_fkey
                    FOREIGN KEY (auth_user_id) REFERENCES auth.users(id) ON DELETE CASCADE;
            END IF;
        END $$;
        """
    )

    op.execute(
        """
        ALTER TABLE public.analysis_runs ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.document_import_jobs ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.documents ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.feedback_analyses ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.feedback_records ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.organization_members ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.organizations ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.project_analysis_summaries ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.projects ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.recommendation_evidence ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.recommendations ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;
        """
    )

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
                EXECUTE $fn$
                    CREATE OR REPLACE FUNCTION private.can_access_project(project_id uuid) RETURNS boolean
                    LANGUAGE sql STABLE SECURITY DEFINER SET search_path TO '' AS $body$
                        SELECT EXISTS (
                            SELECT 1
                            FROM public.projects p
                            JOIN public.organization_members om ON om.organization_id = p.organization_id
                            JOIN public.users u ON u.id = om.user_id
                            WHERE p.id = project_id AND u.auth_user_id = (SELECT auth.uid())
                        );
                    $body$;
                $fn$;

                EXECUTE $fn$
                    CREATE OR REPLACE FUNCTION private.is_org_member(org_id uuid) RETURNS boolean
                    LANGUAGE sql STABLE SECURITY DEFINER SET search_path TO '' AS $body$
                        SELECT EXISTS (
                            SELECT 1
                            FROM public.organization_members om
                            JOIN public.users u ON u.id = om.user_id
                            WHERE om.organization_id = org_id AND u.auth_user_id = (SELECT auth.uid())
                        );
                    $body$;
                $fn$;

                EXECUTE $fn$
                    CREATE OR REPLACE FUNCTION private.is_org_owner(org_id uuid) RETURNS boolean
                    LANGUAGE sql STABLE SECURITY DEFINER SET search_path TO '' AS $body$
                        SELECT EXISTS (
                            SELECT 1
                            FROM public.organization_members om
                            JOIN public.users u ON u.id = om.user_id
                            WHERE om.organization_id = org_id
                              AND om.role = 'owner'
                              AND u.auth_user_id = (SELECT auth.uid())
                        );
                    $body$;
                $fn$;

                REVOKE ALL ON FUNCTION private.can_access_project(uuid) FROM PUBLIC;
                GRANT EXECUTE ON FUNCTION private.can_access_project(uuid) TO authenticated;
                REVOKE ALL ON FUNCTION private.is_org_member(uuid) FROM PUBLIC;
                GRANT EXECUTE ON FUNCTION private.is_org_member(uuid) TO authenticated;
                REVOKE ALL ON FUNCTION private.is_org_owner(uuid) FROM PUBLIC;
                GRANT EXECUTE ON FUNCTION private.is_org_owner(uuid) TO authenticated;

                -- Baseline RLS policies matching backend/database/schema.sql
                DROP POLICY IF EXISTS "Members can view analysis runs" ON public.analysis_runs;
                CREATE POLICY "Members can view analysis runs" ON public.analysis_runs FOR SELECT TO authenticated USING ((SELECT private.can_access_project(analysis_runs.project_id)));

                DROP POLICY IF EXISTS "Members can view documents" ON public.documents;
                CREATE POLICY "Members can view documents" ON public.documents FOR SELECT TO authenticated USING ((SELECT private.can_access_project(documents.project_id)));

                DROP POLICY IF EXISTS "Members can view feedback analyses" ON public.feedback_analyses;
                CREATE POLICY "Members can view feedback analyses" ON public.feedback_analyses FOR SELECT TO authenticated USING ((SELECT private.can_access_project((SELECT d.project_id FROM public.feedback_records fr JOIN public.documents d ON d.id = fr.document_id WHERE fr.id = feedback_analyses.feedback_record_id))));

                DROP POLICY IF EXISTS "Members can view feedback records" ON public.feedback_records;
                CREATE POLICY "Members can view feedback records" ON public.feedback_records FOR SELECT TO authenticated USING ((SELECT private.can_access_project((SELECT d.project_id FROM public.documents d WHERE d.id = feedback_records.document_id))));

                DROP POLICY IF EXISTS "Members can view import jobs" ON public.document_import_jobs;
                CREATE POLICY "Members can view import jobs" ON public.document_import_jobs FOR SELECT TO authenticated USING ((SELECT private.can_access_project((SELECT d.project_id FROM public.documents d WHERE d.id = document_import_jobs.document_id))));

                DROP POLICY IF EXISTS "Members can view project summaries" ON public.project_analysis_summaries;
                CREATE POLICY "Members can view project summaries" ON public.project_analysis_summaries FOR SELECT TO authenticated USING ((SELECT private.can_access_project(project_analysis_summaries.project_id)));

                DROP POLICY IF EXISTS "Members can view projects" ON public.projects;
                CREATE POLICY "Members can view projects" ON public.projects FOR SELECT TO authenticated USING ((SELECT private.is_org_member(projects.organization_id)));

                DROP POLICY IF EXISTS "Members can view recommendation evidence" ON public.recommendation_evidence;
                CREATE POLICY "Members can view recommendation evidence" ON public.recommendation_evidence FOR SELECT TO authenticated USING ((SELECT private.can_access_project((SELECT r.project_id FROM public.recommendations r WHERE r.id = recommendation_evidence.recommendation_id))));

                DROP POLICY IF EXISTS "Members can view recommendations" ON public.recommendations;
                CREATE POLICY "Members can view recommendations" ON public.recommendations FOR SELECT TO authenticated USING ((SELECT private.can_access_project(recommendations.project_id)));

                DROP POLICY IF EXISTS "Members can view their organization" ON public.organizations;
                CREATE POLICY "Members can view their organization" ON public.organizations FOR SELECT TO authenticated USING ((SELECT private.is_org_member(organizations.id)));

                DROP POLICY IF EXISTS "Owners can add organization members" ON public.organization_members;
                CREATE POLICY "Owners can add organization members" ON public.organization_members FOR INSERT TO authenticated WITH CHECK ((SELECT private.is_org_owner(organization_members.organization_id)));

                DROP POLICY IF EXISTS "Owners can create documents" ON public.documents;
                CREATE POLICY "Owners can create documents" ON public.documents FOR INSERT TO authenticated WITH CHECK ((SELECT private.is_org_owner((SELECT p.organization_id FROM public.projects p WHERE p.id = documents.project_id))));

                DROP POLICY IF EXISTS "Owners can create projects" ON public.projects;
                CREATE POLICY "Owners can create projects" ON public.projects FOR INSERT TO authenticated WITH CHECK ((SELECT private.is_org_owner(projects.organization_id)));

                DROP POLICY IF EXISTS "Owners can delete documents" ON public.documents;
                CREATE POLICY "Owners can delete documents" ON public.documents FOR DELETE TO authenticated USING ((SELECT private.is_org_owner((SELECT p.organization_id FROM public.projects p WHERE p.id = documents.project_id))));

                DROP POLICY IF EXISTS "Owners can delete projects" ON public.projects;
                CREATE POLICY "Owners can delete projects" ON public.projects FOR DELETE TO authenticated USING ((SELECT private.is_org_owner(projects.organization_id)));

                DROP POLICY IF EXISTS "Owners can remove organization members" ON public.organization_members;
                CREATE POLICY "Owners can remove organization members" ON public.organization_members FOR DELETE TO authenticated USING ((SELECT private.is_org_owner(organization_members.organization_id)));

                DROP POLICY IF EXISTS "Owners can update documents" ON public.documents;
                CREATE POLICY "Owners can update documents" ON public.documents FOR UPDATE TO authenticated USING ((SELECT private.is_org_owner((SELECT p.organization_id FROM public.projects p WHERE p.id = documents.project_id)))) WITH CHECK ((SELECT private.is_org_owner((SELECT p.organization_id FROM public.projects p WHERE p.id = documents.project_id))));

                DROP POLICY IF EXISTS "Owners can update organization members" ON public.organization_members;
                CREATE POLICY "Owners can update organization members" ON public.organization_members FOR UPDATE TO authenticated USING ((SELECT private.is_org_owner(organization_members.organization_id))) WITH CHECK ((SELECT private.is_org_owner(organization_members.organization_id)));

                DROP POLICY IF EXISTS "Owners can update projects" ON public.projects;
                CREATE POLICY "Owners can update projects" ON public.projects FOR UPDATE TO authenticated USING ((SELECT private.is_org_owner(projects.organization_id))) WITH CHECK ((SELECT private.is_org_owner(projects.organization_id)));

                DROP POLICY IF EXISTS "Owners can update recommendations" ON public.recommendations;
                CREATE POLICY "Owners can update recommendations" ON public.recommendations FOR UPDATE TO authenticated USING ((SELECT private.is_org_owner((SELECT p.organization_id FROM public.projects p WHERE p.id = recommendations.project_id)))) WITH CHECK ((SELECT private.is_org_owner((SELECT p.organization_id FROM public.projects p WHERE p.id = recommendations.project_id))));

                DROP POLICY IF EXISTS "Owners can update their organization" ON public.organizations;
                CREATE POLICY "Owners can update their organization" ON public.organizations FOR UPDATE TO authenticated USING ((SELECT private.is_org_owner(organizations.id))) WITH CHECK ((SELECT private.is_org_owner(organizations.id)));

                DROP POLICY IF EXISTS "Owners can view organization members" ON public.organization_members;
                CREATE POLICY "Owners can view organization members" ON public.organization_members FOR SELECT TO authenticated USING ((SELECT private.is_org_owner(organization_members.organization_id)));

                DROP POLICY IF EXISTS "Owners can view organization users" ON public.users;
                CREATE POLICY "Owners can view organization users" ON public.users FOR SELECT TO authenticated USING ((EXISTS (SELECT 1 FROM public.organization_members om WHERE om.user_id = users.id AND (SELECT private.is_org_owner(om.organization_id)))));

                DROP POLICY IF EXISTS "Users can update their own profile" ON public.users;
                CREATE POLICY "Users can update their own profile" ON public.users FOR UPDATE TO authenticated USING (auth_user_id = (SELECT auth.uid())) WITH CHECK (auth_user_id = (SELECT auth.uid()));
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    """Drop baseline RLS policies, domain tables, and helper functions in dependency order."""
    op.execute(
        """
        -- Drop cross-table policies first so referenced tables can be dropped cleanly without CASCADE.
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM information_schema.tables
                WHERE table_schema = 'public' AND table_name = 'users'
            ) THEN
                DROP POLICY IF EXISTS "Owners can view organization users" ON public.users;
                DROP POLICY IF EXISTS "Users can update their own profile" ON public.users;
            END IF;
        END $$;

        DROP TABLE IF EXISTS public.recommendation_evidence;
        DROP TABLE IF EXISTS public.recommendations;
        DROP TABLE IF EXISTS public.project_analysis_summaries;
        DROP TABLE IF EXISTS public.feedback_analyses;
        DROP TABLE IF EXISTS public.analysis_runs;
        DROP TABLE IF EXISTS public.feedback_records;
        DROP TABLE IF EXISTS public.document_import_jobs;
        DROP TABLE IF EXISTS public.documents;
        DROP TABLE IF EXISTS public.projects;
        DROP TABLE IF EXISTS public.organization_members;
        DROP TABLE IF EXISTS public.users;
        DROP TABLE IF EXISTS public.organizations;
        DROP FUNCTION IF EXISTS private.can_access_project(uuid);
        DROP FUNCTION IF EXISTS private.is_org_member(uuid);
        DROP FUNCTION IF EXISTS private.is_org_owner(uuid);
        """
    )
