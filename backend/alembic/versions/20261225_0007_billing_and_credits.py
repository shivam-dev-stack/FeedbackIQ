"""phase6 billing plans subscriptions credit ledger and razorpay webhooks

Revision ID: 20261225_0007
Revises: 20261224_0006
Create Date: 2026-12-25 12:42:00.000000

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20261225_0007"
down_revision: Union[str, Sequence[str], None] = "20261224_0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create billing plans, organization subscriptions, credit ledger, and webhook event tables."""
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS public.plans (
            code character varying(32) NOT NULL PRIMARY KEY,
            name character varying(64) NOT NULL,
            description text NOT NULL DEFAULT '',
            price_usd_cents integer NOT NULL DEFAULT 0,
            price_inr_paise integer NOT NULL DEFAULT 0,
            billing_interval character varying(16) NOT NULL DEFAULT 'month',
            max_projects integer,
            max_members integer,
            max_feedback_per_month integer,
            monthly_ai_credits integer NOT NULL DEFAULT 0,
            allow_external_ai boolean NOT NULL DEFAULT false,
            razorpay_plan_id_inr character varying(128),
            razorpay_plan_id_usd character varying(128),
            features jsonb NOT NULL DEFAULT '[]'::jsonb,
            is_active boolean NOT NULL DEFAULT true,
            sort_order integer NOT NULL DEFAULT 0,
            created_at timestamp with time zone DEFAULT now() NOT NULL,
            updated_at timestamp with time zone DEFAULT now() NOT NULL,
            CONSTRAINT plans_interval_check CHECK (billing_interval IN ('month', 'year')),
            CONSTRAINT plans_price_nonneg_check CHECK (price_usd_cents >= 0 AND price_inr_paise >= 0),
            CONSTRAINT plans_credits_nonneg_check CHECK (monthly_ai_credits >= 0),
            CONSTRAINT plans_limits_positive_check CHECK (
                (max_projects IS NULL OR max_projects >= 1)
                AND (max_members IS NULL OR max_members >= 1)
                AND (max_feedback_per_month IS NULL OR max_feedback_per_month >= 1)
            )
        );

        DROP TRIGGER IF EXISTS trg_plans_set_updated_at ON public.plans;
        CREATE TRIGGER trg_plans_set_updated_at
            BEFORE UPDATE ON public.plans
            FOR EACH ROW
            EXECUTE FUNCTION private.set_updated_at();

        INSERT INTO public.plans (
            code, name, description, price_usd_cents, price_inr_paise, billing_interval,
            max_projects, max_members, max_feedback_per_month, monthly_ai_credits,
            allow_external_ai, features, is_active, sort_order
        ) VALUES
        (
            'free', 'Free',
            'Explore FeedbackIQ with local deterministic NLP analysis and core dashboards.',
            0, 0, 'month',
            1, 2, 250, 0,
            false,
            '["1 project", "Up to 2 team members", "250 feedback records / month", "Local NLP sentiment & topic analysis", "CSV & JSON export"]'::jsonb,
            true, 0
        ),
        (
            'starter', 'Starter',
            'For early-stage teams collecting customer feedback and running AI insights.',
            1900, 159900, 'month',
            5, 5, 2500, 1500,
            true,
            '["Up to 5 projects", "Up to 5 team members", "2,500 feedback records / month", "1,500 external AI credits / month", "Unlimited local NLP analysis", "CSV/XLSX imports & evidence explorer"]'::jsonb,
            true, 1
        ),
        (
            'growth', 'Growth',
            'Built for product teams turning recurring feedback into prioritized decisions.',
            4900, 399900, 'month',
            NULL, 15, 25000, 10000,
            true,
            '["Unlimited projects", "Up to 15 team members", "25,000 feedback records / month", "10,000 external AI credits / month", "Unlimited local NLP analysis", "Audit logs & retention controls"]'::jsonb,
            true, 2
        ),
        (
            'scale', 'Scale',
            'For growing organizations with high feedback volume and multi-team governance.',
            9900, 799900, 'month',
            NULL, NULL, 100000, 35000,
            true,
            '["Unlimited projects", "Unlimited team members", "100,000 feedback records / month", "35,000 external AI credits / month", "Unlimited local NLP analysis", "Priority support & governance controls"]'::jsonb,
            true, 3
        )
        ON CONFLICT (code) DO NOTHING;

        CREATE TABLE IF NOT EXISTS public.organization_subscriptions (
            organization_id uuid NOT NULL PRIMARY KEY REFERENCES public.organizations(id) ON DELETE CASCADE,
            plan_code character varying(32) NOT NULL REFERENCES public.plans(code),
            status character varying(24) NOT NULL DEFAULT 'active',
            currency character varying(3) NOT NULL DEFAULT 'INR',
            billing_provider character varying(24) NOT NULL DEFAULT 'manual',
            provider_customer_id character varying(128),
            provider_subscription_id character varying(128),
            provider_order_id character varying(128),
            current_period_start timestamp with time zone DEFAULT now() NOT NULL,
            current_period_end timestamp with time zone NOT NULL,
            cancel_at_period_end boolean DEFAULT false NOT NULL,
            credits_balance integer DEFAULT 0 NOT NULL,
            credits_allocated integer DEFAULT 0 NOT NULL,
            created_at timestamp with time zone DEFAULT now() NOT NULL,
            updated_at timestamp with time zone DEFAULT now() NOT NULL,
            CONSTRAINT org_sub_status_check CHECK (status IN ('active', 'trialing', 'past_due', 'cancelled', 'pending')),
            CONSTRAINT org_sub_currency_check CHECK (currency IN ('INR', 'USD')),
            CONSTRAINT org_sub_provider_check CHECK (billing_provider IN ('manual', 'razorpay')),
            CONSTRAINT org_sub_credits_nonneg_check CHECK (credits_balance >= 0 AND credits_allocated >= 0)
        );

        CREATE UNIQUE INDEX IF NOT EXISTS idx_org_sub_provider_subscription_id
            ON public.organization_subscriptions USING btree (provider_subscription_id)
            WHERE provider_subscription_id IS NOT NULL;

        DROP TRIGGER IF EXISTS trg_org_subscriptions_set_updated_at ON public.organization_subscriptions;
        CREATE TRIGGER trg_org_subscriptions_set_updated_at
            BEFORE UPDATE ON public.organization_subscriptions
            FOR EACH ROW
            EXECUTE FUNCTION private.set_updated_at();

        CREATE TABLE IF NOT EXISTS public.credit_ledger (
            id uuid DEFAULT gen_random_uuid() NOT NULL PRIMARY KEY,
            organization_id uuid NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
            entry_type character varying(24) NOT NULL,
            credits_delta integer NOT NULL,
            balance_after integer NOT NULL,
            analysis_run_id uuid REFERENCES public.analysis_runs(id) ON DELETE SET NULL,
            provider character varying(32),
            model_name character varying(100),
            prompt_tokens integer,
            completion_tokens integer,
            total_tokens integer,
            description text NOT NULL DEFAULT '',
            metadata jsonb DEFAULT '{}'::jsonb NOT NULL,
            idempotency_key character varying(128),
            created_at timestamp with time zone DEFAULT now() NOT NULL,
            CONSTRAINT credit_ledger_entry_type_check CHECK (entry_type IN ('grant', 'reset', 'deduct', 'refund', 'adjustment')),
            CONSTRAINT credit_ledger_balance_nonneg_check CHECK (balance_after >= 0)
        );

        CREATE INDEX IF NOT EXISTS idx_credit_ledger_org_created_at
            ON public.credit_ledger USING btree (organization_id, created_at DESC);
        CREATE UNIQUE INDEX IF NOT EXISTS idx_credit_ledger_idempotency_key
            ON public.credit_ledger USING btree (idempotency_key)
            WHERE idempotency_key IS NOT NULL;

        CREATE TABLE IF NOT EXISTS public.billing_webhook_events (
            id uuid DEFAULT gen_random_uuid() NOT NULL PRIMARY KEY,
            provider character varying(32) NOT NULL,
            event_id character varying(128) NOT NULL,
            event_type character varying(100) NOT NULL,
            payload jsonb DEFAULT '{}'::jsonb NOT NULL,
            processed_at timestamp with time zone DEFAULT now() NOT NULL,
            CONSTRAINT billing_webhook_events_provider_event_key UNIQUE (provider, event_id)
        );

        ALTER TABLE public.analysis_runs
            ADD COLUMN IF NOT EXISTS credits_charged integer DEFAULT 0 NOT NULL,
            ADD COLUMN IF NOT EXISTS total_tokens integer DEFAULT 0 NOT NULL;

        ALTER TABLE public.plans ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.organization_subscriptions ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.credit_ledger ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.billing_webhook_events ENABLE ROW LEVEL SECURITY;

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
                DROP POLICY IF EXISTS "Authenticated users can read plans" ON public.plans;
                CREATE POLICY "Authenticated users can read plans" ON public.plans
                    FOR SELECT TO authenticated
                    USING (is_active = true);

                DROP POLICY IF EXISTS "Members can view org subscription" ON public.organization_subscriptions;
                CREATE POLICY "Members can view org subscription" ON public.organization_subscriptions
                    FOR SELECT TO authenticated
                    USING ((SELECT private.is_org_member(organization_subscriptions.organization_id)));

                DROP POLICY IF EXISTS "Admins and owners can view credit ledger" ON public.credit_ledger;
                CREATE POLICY "Admins and owners can view credit ledger" ON public.credit_ledger
                    FOR SELECT TO authenticated
                    USING ((SELECT private.is_org_admin_or_owner(credit_ledger.organization_id)));
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    """Drop billing plans, subscriptions, credit ledger, webhook events, and analysis run usage cols."""
    op.execute(
        """
        ALTER TABLE public.analysis_runs
            DROP COLUMN IF EXISTS total_tokens,
            DROP COLUMN IF EXISTS credits_charged;
        DROP TABLE IF EXISTS public.billing_webhook_events;
        DROP INDEX IF EXISTS public.idx_credit_ledger_idempotency_key;
        DROP INDEX IF EXISTS public.idx_credit_ledger_org_created_at;
        DROP TABLE IF EXISTS public.credit_ledger;
        DROP TRIGGER IF EXISTS trg_org_subscriptions_set_updated_at ON public.organization_subscriptions;
        DROP INDEX IF EXISTS public.idx_org_sub_provider_subscription_id;
        DROP TABLE IF EXISTS public.organization_subscriptions;
        DROP TRIGGER IF EXISTS trg_plans_set_updated_at ON public.plans;
        DROP TABLE IF EXISTS public.plans;
        """
    )
