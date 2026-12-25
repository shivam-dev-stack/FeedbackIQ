'use client';

import { useState } from 'react';
import Link from 'next/link';
import { useQuery } from '@tanstack/react-query';
import { Check, Sparkles } from 'lucide-react';
import {
  formatPlanPrice,
  listPlans,
  type BillingCurrency,
  type PlanItem,
} from '@/lib/billingApi';
import { queryKeys } from '@/lib/queryKeys';

const FALLBACK_PLANS: PlanItem[] = [
  {
    code: 'free',
    name: 'Free',
    description: 'Explore FeedbackIQ with local deterministic NLP analysis and core dashboards.',
    price_usd_cents: 0,
    price_inr_paise: 0,
    billing_interval: 'month',
    max_projects: 1,
    max_members: 2,
    max_feedback_per_month: 250,
    monthly_ai_credits: 0,
    allow_external_ai: false,
    features: [
      '1 project',
      'Up to 2 team members',
      '250 feedback records / month',
      'Local NLP sentiment & topic analysis',
      'CSV & JSON export',
    ],
    sort_order: 0,
  },
  {
    code: 'starter',
    name: 'Starter',
    description: 'For early-stage teams collecting customer feedback and running AI insights.',
    price_usd_cents: 1900,
    price_inr_paise: 159900,
    billing_interval: 'month',
    max_projects: 5,
    max_members: 5,
    max_feedback_per_month: 2500,
    monthly_ai_credits: 1500,
    allow_external_ai: true,
    features: [
      'Up to 5 projects',
      'Up to 5 team members',
      '2,500 feedback records / month',
      '1,500 external AI credits / month',
      'Unlimited local NLP analysis',
      'CSV/XLSX imports & evidence explorer',
    ],
    sort_order: 1,
  },
  {
    code: 'growth',
    name: 'Growth',
    description: 'Built for product teams turning recurring feedback into prioritized decisions.',
    price_usd_cents: 4900,
    price_inr_paise: 399900,
    billing_interval: 'month',
    max_projects: null,
    max_members: 15,
    max_feedback_per_month: 25000,
    monthly_ai_credits: 10000,
    allow_external_ai: true,
    features: [
      'Unlimited projects',
      'Up to 15 team members',
      '25,000 feedback records / month',
      '10,000 external AI credits / month',
      'Unlimited local NLP analysis',
      'Audit logs & retention controls',
    ],
    sort_order: 2,
  },
  {
    code: 'scale',
    name: 'Scale',
    description: 'For growing organizations with high feedback volume and multi-team governance.',
    price_usd_cents: 9900,
    price_inr_paise: 799900,
    billing_interval: 'month',
    max_projects: null,
    max_members: null,
    max_feedback_per_month: 100000,
    monthly_ai_credits: 35000,
    allow_external_ai: true,
    features: [
      'Unlimited projects',
      'Unlimited team members',
      '100,000 feedback records / month',
      '35,000 external AI credits / month',
      'Unlimited local NLP analysis',
      'Priority support & governance controls',
    ],
    sort_order: 3,
  },
];

export default function PricingPage() {
  const [currency, setCurrency] = useState<BillingCurrency>('INR');

  const plansQuery = useQuery({
    queryKey: queryKeys.plans,
    queryFn: listPlans,
    staleTime: 5 * 60 * 1000,
  });

  const plans = plansQuery.data && plansQuery.data.length > 0 ? plansQuery.data : FALLBACK_PLANS;

  return (
    <main className="min-h-screen bg-slate-950 text-slate-50">
      <section className="relative overflow-hidden">
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_top,_rgba(59,130,246,0.22),transparent_40%),radial-gradient(circle_at_bottom_right,_rgba(168,85,247,0.18),transparent_25%)]" />

        <div className="relative mx-auto max-w-7xl px-6 py-20 sm:px-8 lg:px-12">
          <div className="mx-auto max-w-3xl text-center">
            <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-sky-500/30 bg-sky-500/10 px-3 py-1 text-sm font-medium text-sky-200">
              <Sparkles className="h-3.5 w-3.5" />
              Simple plans with transparent AI credit allocation
            </div>

            <h1 className="text-4xl font-bold tracking-tight text-white sm:text-5xl lg:text-6xl">
              Turn customer feedback into product momentum.
            </h1>

            <p className="mt-6 text-lg text-slate-300 sm:text-xl">
              Local deterministic NLP analysis is always free. Monthly AI credits are only consumed when you opt in to external AI (Gemini) analysis on uncached records.
            </p>

            <div className="mt-8 inline-flex items-center rounded-full border border-slate-700 bg-slate-900 p-1">
              {(['INR', 'USD'] as BillingCurrency[]).map((cur) => (
                <button
                  key={cur}
                  type="button"
                  onClick={() => setCurrency(cur)}
                  className={`rounded-full px-4 py-1.5 text-xs font-semibold transition-colors ${
                    currency === cur
                      ? 'bg-sky-400 text-slate-950'
                      : 'text-slate-300 hover:text-white'
                  }`}
                >
                  {cur === 'INR' ? 'INR (₹)' : 'USD ($)'}
                </button>
              ))}
            </div>
          </div>

          <div className="mt-14 grid gap-6 md:grid-cols-2 xl:grid-cols-4">
            {plans.map((plan) => {
              const featured = plan.code === 'growth';
              return (
                <div
                  key={plan.code}
                  className={[
                    'relative flex flex-col rounded-3xl border p-7 shadow-2xl shadow-slate-950/30 transition-all duration-200',
                    featured
                      ? 'border-sky-400 bg-sky-500/10 ring-1 ring-sky-400/30'
                      : 'border-slate-800 bg-slate-900/70',
                  ].join(' ')}
                >
                  {featured && (
                    <div className="absolute -top-3.5 left-1/2 -translate-x-1/2 rounded-full bg-sky-400 px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.14em] text-slate-950">
                      Most popular
                    </div>
                  )}

                  <h2 className="text-xl font-semibold text-white">{plan.name}</h2>
                  <div className="mt-5 flex items-end gap-1.5">
                    <span className="text-4xl font-bold text-white">
                      {formatPlanPrice(plan, currency)}
                    </span>
                    <span className="pb-1 text-sm text-slate-400">/{plan.billing_interval}</span>
                  </div>

                  <p className="mt-3 text-sm leading-6 text-slate-300">{plan.description}</p>

                  <div className="mt-4 rounded-xl border border-slate-700/80 bg-slate-950/50 px-3.5 py-2.5 text-xs text-slate-200">
                    <span className="font-semibold text-white">
                      {plan.monthly_ai_credits.toLocaleString()}
                    </span>{' '}
                    external AI credits / mo
                    <span className="block text-[11px] text-slate-400">
                      {plan.allow_external_ai
                        ? 'Cached records always cost 0 credits'
                        : 'Includes unlimited local NLP analysis'}
                    </span>
                  </div>

                  <Link
                    href={plan.code === 'free' ? '/signup' : `/dashboard/billing?plan=${plan.code}`}
                    className={[
                      'mt-6 block w-full rounded-xl px-4 py-3 text-center text-sm font-semibold transition-colors',
                      featured
                        ? 'bg-sky-400 text-slate-950 hover:bg-sky-300'
                        : 'bg-slate-100 text-slate-900 hover:bg-white',
                    ].join(' ')}
                  >
                    {plan.code === 'free' ? 'Get started free' : `Choose ${plan.name}`}
                  </Link>

                  <ul className="mt-7 space-y-3">
                    {plan.features.map((feature) => (
                      <li key={feature} className="flex items-start gap-2.5 text-sm text-slate-200">
                        <span className="mt-0.5 inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-emerald-500/15 text-emerald-300">
                          <Check className="h-3 w-3" />
                        </span>
                        <span>{feature}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              );
            })}
          </div>
        </div>
      </section>
    </main>
  );
}
