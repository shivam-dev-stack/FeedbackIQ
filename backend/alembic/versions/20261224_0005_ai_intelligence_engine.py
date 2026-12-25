"""phase3 ai intelligence engine schema

Revision ID: 20261224_0005
Revises: 20261224_0004
Create Date: 2026-12-25 08:06:00.000000

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20261224_0005"
down_revision: Union[str, Sequence[str], None] = "20261224_0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create AI policy, embedding, cluster, and trend tables and extend analysis/recommendation tables."""
    # Enable pgvector extension when available (e.g. Supabase PostgreSQL).
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM pg_available_extensions WHERE name = 'vector'
            ) THEN
                CREATE EXTENSION IF NOT EXISTS vector;
            END IF;
        END $$;
        """
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS public.organization_ai_policies (
            organization_id uuid NOT NULL PRIMARY KEY REFERENCES public.organizations(id) ON DELETE CASCADE,
            allow_external_ai boolean DEFAULT false NOT NULL,
            allowed_providers jsonb DEFAULT '["local"]'::jsonb NOT NULL,
            redact_pii_before_external boolean DEFAULT true NOT NULL,
            retain_raw_output boolean DEFAULT true NOT NULL,
            updated_by uuid REFERENCES public.users(id) ON DELETE SET NULL,
            created_at timestamp with time zone DEFAULT now() NOT NULL,
            updated_at timestamp with time zone DEFAULT now() NOT NULL
        );

        DROP TRIGGER IF EXISTS trg_organization_ai_policies_set_updated_at ON public.organization_ai_policies;
        CREATE TRIGGER trg_organization_ai_policies_set_updated_at
            BEFORE UPDATE ON public.organization_ai_policies
            FOR EACH ROW
            EXECUTE FUNCTION private.set_updated_at();

        CREATE TABLE IF NOT EXISTS public.feedback_embeddings (
            id uuid DEFAULT gen_random_uuid() NOT NULL PRIMARY KEY,
            organization_id uuid NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
            project_id uuid NOT NULL REFERENCES public.projects(id) ON DELETE CASCADE,
            feedback_record_id uuid NOT NULL REFERENCES public.feedback_records(id) ON DELETE CASCADE,
            provider character varying(50) NOT NULL,
            model_name character varying(100) NOT NULL,
            dimensions integer NOT NULL,
            content_hash character varying(64),
            embedding jsonb NOT NULL,
            created_at timestamp with time zone DEFAULT now() NOT NULL,
            CONSTRAINT feedback_embeddings_record_provider_model_key
                UNIQUE (feedback_record_id, provider, model_name),
            CONSTRAINT feedback_embeddings_dimensions_check CHECK (dimensions > 0)
        );

        CREATE INDEX IF NOT EXISTS idx_feedback_embeddings_project_id
            ON public.feedback_embeddings USING btree (project_id);
        CREATE INDEX IF NOT EXISTS idx_feedback_embeddings_record_id
            ON public.feedback_embeddings USING btree (feedback_record_id);

        CREATE TABLE IF NOT EXISTS public.feedback_clusters (
            id uuid DEFAULT gen_random_uuid() NOT NULL PRIMARY KEY,
            project_id uuid NOT NULL REFERENCES public.projects(id) ON DELETE CASCADE,
            analysis_run_id uuid NOT NULL REFERENCES public.analysis_runs(id) ON DELETE CASCADE,
            label character varying(200) NOT NULL,
            keywords jsonb DEFAULT '[]'::jsonb NOT NULL,
            feedback_count integer DEFAULT 0 NOT NULL,
            sentiment_counts jsonb DEFAULT '{}'::jsonb NOT NULL,
            avg_sentiment_score numeric(5,4),
            representative_feedback_ids jsonb DEFAULT '[]'::jsonb NOT NULL,
            created_at timestamp with time zone DEFAULT now() NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_feedback_clusters_project_id
            ON public.feedback_clusters USING btree (project_id);
        CREATE INDEX IF NOT EXISTS idx_feedback_clusters_run_id
            ON public.feedback_clusters USING btree (analysis_run_id);

        CREATE TABLE IF NOT EXISTS public.trend_snapshots (
            id uuid DEFAULT gen_random_uuid() NOT NULL PRIMARY KEY,
            project_id uuid NOT NULL REFERENCES public.projects(id) ON DELETE CASCADE,
            analysis_run_id uuid NOT NULL REFERENCES public.analysis_runs(id) ON DELETE CASCADE,
            topic character varying(150) NOT NULL,
            window_start timestamp with time zone,
            window_end timestamp with time zone,
            current_count integer DEFAULT 0 NOT NULL,
            previous_count integer DEFAULT 0 NOT NULL,
            delta_ratio numeric(8,4),
            direction character varying(20) NOT NULL,
            negative_share numeric(5,4),
            created_at timestamp with time zone DEFAULT now() NOT NULL,
            CONSTRAINT trend_snapshots_direction_check
                CHECK ((direction)::text = ANY (ARRAY['rising'::text, 'falling'::text, 'stable'::text, 'new'::text])),
            CONSTRAINT trend_snapshots_negative_share_check
                CHECK (negative_share IS NULL OR (negative_share >= 0::numeric AND negative_share <= 1::numeric))
        );

        CREATE INDEX IF NOT EXISTS idx_trend_snapshots_project_id
            ON public.trend_snapshots USING btree (project_id);
        CREATE INDEX IF NOT EXISTS idx_trend_snapshots_run_id
            ON public.trend_snapshots USING btree (analysis_run_id);

        ALTER TABLE public.analysis_runs
            ADD COLUMN IF NOT EXISTS embedding_provider character varying(50),
            ADD COLUMN IF NOT EXISTS embedding_model character varying(100),
            ADD COLUMN IF NOT EXISTS pipeline_version character varying(30),
            ADD COLUMN IF NOT EXISTS external_ai_used boolean DEFAULT false NOT NULL,
            ADD COLUMN IF NOT EXISTS reprocess_existing boolean DEFAULT false NOT NULL,
            ADD COLUMN IF NOT EXISTS cache_hits integer DEFAULT 0 NOT NULL,
            ADD COLUMN IF NOT EXISTS cache_misses integer DEFAULT 0 NOT NULL;

        ALTER TABLE public.feedback_analyses
            ADD COLUMN IF NOT EXISTS language character varying(16),
            ADD COLUMN IF NOT EXISTS normalized_text text,
            ADD COLUMN IF NOT EXISTS redacted_text text,
            ADD COLUMN IF NOT EXISTS pii_detected boolean DEFAULT false NOT NULL,
            ADD COLUMN IF NOT EXISTS pii_entities jsonb DEFAULT '[]'::jsonb NOT NULL,
            ADD COLUMN IF NOT EXISTS prompt_injection_flagged boolean DEFAULT false NOT NULL,
            ADD COLUMN IF NOT EXISTS injection_signals jsonb DEFAULT '[]'::jsonb NOT NULL,
            ADD COLUMN IF NOT EXISTS aspects jsonb DEFAULT '[]'::jsonb NOT NULL,
            ADD COLUMN IF NOT EXISTS emotions jsonb DEFAULT '[]'::jsonb NOT NULL,
            ADD COLUMN IF NOT EXISTS provider character varying(50),
            ADD COLUMN IF NOT EXISTS model_name character varying(100),
            ADD COLUMN IF NOT EXISTS prompt_version character varying(50),
            ADD COLUMN IF NOT EXISTS content_hash character varying(64);

        CREATE INDEX IF NOT EXISTS idx_feedback_analyses_cache_lookup
            ON public.feedback_analyses USING btree (feedback_record_id, content_hash, provider, model_name, prompt_version);

        ALTER TABLE public.recommendations
            ADD COLUMN IF NOT EXISTS impact_estimation text,
            ADD COLUMN IF NOT EXISTS confidence_score numeric(5,4),
            ADD COLUMN IF NOT EXISTS evidence_count integer DEFAULT 0 NOT NULL,
            ADD COLUMN IF NOT EXISTS is_model_generated boolean DEFAULT true NOT NULL,
            ADD COLUMN IF NOT EXISTS generated_at timestamp with time zone DEFAULT now() NOT NULL,
            ADD COLUMN IF NOT EXISTS updated_at timestamp with time zone DEFAULT now() NOT NULL;

        ALTER TABLE public.recommendations
            DROP CONSTRAINT IF EXISTS recommendations_confidence_score_check;
        ALTER TABLE public.recommendations
            ADD CONSTRAINT recommendations_confidence_score_check
            CHECK (confidence_score IS NULL OR (confidence_score >= 0::numeric AND confidence_score <= 1::numeric));

        DROP TRIGGER IF EXISTS trg_recommendations_set_updated_at ON public.recommendations;
        CREATE TRIGGER trg_recommendations_set_updated_at
            BEFORE UPDATE ON public.recommendations
            FOR EACH ROW
            EXECUTE FUNCTION private.set_updated_at();
        """
    )

    # Enable native pgvector column when the vector extension is installed.
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector') THEN
                IF NOT EXISTS (
                    SELECT 1 FROM information_schema.columns
                    WHERE table_schema = 'public'
                      AND table_name = 'feedback_embeddings'
                      AND column_name = 'vector_64'
                ) THEN
                    ALTER TABLE public.feedback_embeddings
                        ADD COLUMN vector_64 vector(64);
                END IF;
            END IF;
        END $$;
        """
    )

    # Enable RLS and policies on all new AI tables.
    op.execute(
        """
        ALTER TABLE public.organization_ai_policies ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.feedback_embeddings ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.feedback_clusters ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.trend_snapshots ENABLE ROW LEVEL SECURITY;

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
                DROP POLICY IF EXISTS "Members can view org AI policy" ON public.organization_ai_policies;
                CREATE POLICY "Members can view org AI policy" ON public.organization_ai_policies
                    FOR SELECT TO authenticated
                    USING ((SELECT private.is_org_member(organization_ai_policies.organization_id)));

                DROP POLICY IF EXISTS "Admins and owners can manage org AI policy" ON public.organization_ai_policies;
                CREATE POLICY "Admins and owners can manage org AI policy" ON public.organization_ai_policies
                    FOR ALL TO authenticated
                    USING ((SELECT private.is_org_admin_or_owner(organization_ai_policies.organization_id)))
                    WITH CHECK ((SELECT private.is_org_admin_or_owner(organization_ai_policies.organization_id)));

                DROP POLICY IF EXISTS "Members can view feedback embeddings" ON public.feedback_embeddings;
                CREATE POLICY "Members can view feedback embeddings" ON public.feedback_embeddings
                    FOR SELECT TO authenticated
                    USING ((SELECT private.can_access_project(feedback_embeddings.project_id)));

                DROP POLICY IF EXISTS "Members can view feedback clusters" ON public.feedback_clusters;
                CREATE POLICY "Members can view feedback clusters" ON public.feedback_clusters
                    FOR SELECT TO authenticated
                    USING ((SELECT private.can_access_project(feedback_clusters.project_id)));

                DROP POLICY IF EXISTS "Members can view trend snapshots" ON public.trend_snapshots;
                CREATE POLICY "Members can view trend snapshots" ON public.trend_snapshots
                    FOR SELECT TO authenticated
                    USING ((SELECT private.can_access_project(trend_snapshots.project_id)));
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    """Remove Phase 3 AI intelligence engine tables and columns."""
    op.execute(
        """
        DROP TRIGGER IF EXISTS trg_recommendations_set_updated_at ON public.recommendations;
        ALTER TABLE public.recommendations
            DROP CONSTRAINT IF EXISTS recommendations_confidence_score_check,
            DROP COLUMN IF EXISTS updated_at,
            DROP COLUMN IF EXISTS generated_at,
            DROP COLUMN IF EXISTS is_model_generated,
            DROP COLUMN IF EXISTS evidence_count,
            DROP COLUMN IF EXISTS confidence_score,
            DROP COLUMN IF EXISTS impact_estimation;

        DROP INDEX IF EXISTS public.idx_feedback_analyses_cache_lookup;
        ALTER TABLE public.feedback_analyses
            DROP COLUMN IF EXISTS content_hash,
            DROP COLUMN IF EXISTS prompt_version,
            DROP COLUMN IF EXISTS model_name,
            DROP COLUMN IF EXISTS provider,
            DROP COLUMN IF EXISTS emotions,
            DROP COLUMN IF EXISTS aspects,
            DROP COLUMN IF EXISTS injection_signals,
            DROP COLUMN IF EXISTS prompt_injection_flagged,
            DROP COLUMN IF EXISTS pii_entities,
            DROP COLUMN IF EXISTS pii_detected,
            DROP COLUMN IF EXISTS redacted_text,
            DROP COLUMN IF EXISTS normalized_text,
            DROP COLUMN IF EXISTS language;

        ALTER TABLE public.analysis_runs
            DROP COLUMN IF EXISTS cache_misses,
            DROP COLUMN IF EXISTS cache_hits,
            DROP COLUMN IF EXISTS reprocess_existing,
            DROP COLUMN IF EXISTS external_ai_used,
            DROP COLUMN IF EXISTS pipeline_version,
            DROP COLUMN IF EXISTS embedding_model,
            DROP COLUMN IF EXISTS embedding_provider;

        DROP TRIGGER IF EXISTS trg_organization_ai_policies_set_updated_at ON public.organization_ai_policies;
        DROP TABLE IF EXISTS public.trend_snapshots;
        DROP TABLE IF EXISTS public.feedback_clusters;
        DROP TABLE IF EXISTS public.feedback_embeddings;
        DROP TABLE IF EXISTS public.organization_ai_policies;
        """
    )
