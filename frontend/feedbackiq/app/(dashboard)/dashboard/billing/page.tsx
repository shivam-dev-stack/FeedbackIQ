'use client';

import React, { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, CreditCard, RefreshCw, Sparkles, Zap } from 'lucide-react';
import {
  cancelOrganizationSubscription,
  createCheckoutOrder,
  formatPlanPrice,
  getOrganizationBilling,
  listCreditLedger,
  listPlans,
  verifyCheckoutPayment,
  type BillingCurrency,
  type PaidPlanCode,
} from '@/lib/billingApi';
import { queryKeys } from '@/lib/queryKeys';
import { useWorkspace } from '@/components/dashboard/WorkspaceContext';

declare global {
  interface Window {
    Razorpay?: new (options: Record<string, unknown>) => {
      open: () => void;
    };
  }
}

function loadRazorpayScript(): Promise<boolean> {
  if (typeof window === 'undefined') return Promise.resolve(false);
  if (window.Razorpay) return Promise.resolve(true);
  return new Promise((resolve) => {
    const script = document.createElement('script');
    script.src = 'https://checkout.razorpay.com/v1/checkout.js';
    script.async = true;
    script.onload = () => resolve(true);
    script.onerror = () => resolve(false);
    document.body.appendChild(script);
  });
}

function usagePercent(used: number, limit: number | null): number {
  if (!limit || limit <= 0) return 0;
  return Math.min(100, Math.round((used / limit) * 100));
}

export default function BillingPage() {
  const { activeOrg, activeRole, canManageOrg, user, isLoading } = useWorkspace();
  const queryClient = useQueryClient();
  const isOwner = activeRole === 'owner';

  const [currency, setCurrency] = useState<BillingCurrency>('INR');
  const [busyPlan, setBusyPlan] = useState<string | null>(null);
  const [cancelling, setCancelling] = useState(false);
  const [notice, setNotice] = useState<{ type: 'error' | 'success'; text: string } | null>(null);

  const orgId = activeOrg?.organization_id ?? '';

  const billingQuery = useQuery({
    queryKey: queryKeys.billing(orgId),
    queryFn: () => getOrganizationBilling(orgId),
    enabled: Boolean(orgId),
  });

  const plansQuery = useQuery({
    queryKey: queryKeys.plans,
    queryFn: listPlans,
    staleTime: 5 * 60 * 1000,
  });

  const ledgerQuery = useQuery({
    queryKey: queryKeys.creditLedger(orgId),
    queryFn: () => listCreditLedger(orgId, 50),
    enabled: Boolean(orgId && canManageOrg),
  });

  const billing = billingQuery.data ?? null;
  const plans = plansQuery.data ?? [];
  const ledger = ledgerQuery.data ?? [];

  const handleUpgrade = async (planCode: PaidPlanCode) => {
    if (!activeOrg || !canManageOrg) return;
    setNotice(null);
    setBusyPlan(planCode);
    try {
      const order = await createCheckoutOrder(activeOrg.organization_id, planCode, currency);
      const loaded = await loadRazorpayScript();
      if (!loaded || !window.Razorpay) {
        setNotice({
          type: 'error',
          text: 'Unable to load Razorpay Checkout script. Please check your network and try again.',
        });
        setBusyPlan(null);
        return;
      }

      const rzp = new window.Razorpay({
        key: order.key_id,
        amount: order.amount,
        currency: order.currency,
        name: 'FeedbackIQ',
        description: `${order.plan_name} Plan (${order.currency})`,
        order_id: order.order_id,
        prefill: {
          email: user?.email ?? '',
          name: user?.full_name ?? '',
        },
        handler: async (resp: Record<string, string>) => {
          try {
            await verifyCheckoutPayment(activeOrg.organization_id, {
              plan_code: planCode,
              currency,
              razorpay_order_id: resp.razorpay_order_id,
              razorpay_payment_id: resp.razorpay_payment_id,
              razorpay_signature: resp.razorpay_signature,
            });
            await Promise.all([
              queryClient.invalidateQueries({ queryKey: queryKeys.billing(orgId) }),
              queryClient.invalidateQueries({ queryKey: queryKeys.creditLedger(orgId) }),
            ]);
            setNotice({
              type: 'success',
              text: `${order.plan_name} plan activated and monthly AI credits allocated.`,
            });
          } catch (err) {
            setNotice({
              type: 'error',
              text:
                err instanceof Error
                  ? err.message
                  : 'Payment captured but verification failed. Please contact support.',
            });
          } finally {
            setBusyPlan(null);
          }
        },
        modal: {
          ondismiss: () => setBusyPlan(null),
        },
      });
      rzp.open();
    } catch (err) {
      setNotice({
        type: 'error',
        text: err instanceof Error ? err.message : 'Unable to start Razorpay checkout.',
      });
      setBusyPlan(null);
    }
  };

  const handleCancel = async () => {
    if (!activeOrg || !isOwner) return;
    setCancelling(true);
    setNotice(null);
    try {
      await cancelOrganizationSubscription(activeOrg.organization_id);
      await queryClient.invalidateQueries({ queryKey: queryKeys.billing(orgId) });
      setNotice({
        type: 'success',
        text: 'Subscription scheduled to revert to Free at the end of the current period.',
      });
    } catch (err) {
      setNotice({
        type: 'error',
        text: err instanceof Error ? err.message : 'Unable to cancel subscription.',
      });
    } finally {
      setCancelling(false);
    }
  };

  if (isLoading || billingQuery.isLoading) {
    return (
      <main className="mx-auto max-w-6xl space-y-6 px-5 py-8 sm:px-8">
        <div className="h-8 w-56 animate-pulse rounded-lg bg-slate-200" />
        <div className="grid gap-4 sm:grid-cols-4">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="h-28 animate-pulse rounded-xl bg-slate-200" />
          ))}
        </div>
      </main>
    );
  }

  const usage = billing?.usage;
  const creditsPct =
    usage && usage.credits_allocated > 0
      ? Math.min(100, Math.round((usage.credits_balance / usage.credits_allocated) * 100))
      : 0;

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-5 py-8 sm:px-8">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
            {activeOrg?.organization_name ?? 'Organization'}
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-slate-900">
            Billing &amp; AI Credit Usage
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Local NLP analysis costs 0 credits. External AI (Gemini) deducts{' '}
            {usage?.external_ai_cost_per_record ?? 1} credit per uncached record.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <div className="inline-flex rounded-lg border border-slate-200 bg-white p-0.5">
            {(['INR', 'USD'] as BillingCurrency[]).map((cur) => (
              <button
                key={cur}
                type="button"
                onClick={() => setCurrency(cur)}
                className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                  currency === cur ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-50'
                }`}
              >
                {cur}
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={() => {
              void billingQuery.refetch();
              if (canManageOrg) void ledgerQuery.refetch();
            }}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
        </div>
      </header>

      {notice && (
        <div
          role={notice.type === 'error' ? 'alert' : 'status'}
          className={`rounded-lg border px-4 py-3 text-sm ${
            notice.type === 'error'
              ? 'border-rose-200 bg-rose-50 text-rose-800'
              : 'border-emerald-200 bg-emerald-50 text-emerald-800'
          }`}
        >
          {notice.text}
        </div>
      )}

      {billing && !billing.razorpay_configured && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
          Razorpay checkout keys (<code>RAZORPAY_KEY_ID</code>, <code>RAZORPAY_KEY_SECRET</code>)
          are not configured on the backend yet. Plan quotas and credit tracking are active; upgrades
          will open Razorpay once keys are added.
        </div>
      )}

      {billing && usage && (
        <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="flex items-center justify-between text-slate-500">
              <span className="text-xs font-semibold uppercase tracking-wide">Current plan</span>
              <CreditCard className="h-4 w-4" />
            </div>
            <p className="mt-2 text-2xl font-bold text-slate-900">{billing.plan.name}</p>
            <p className="mt-1 text-xs text-slate-500">
              {billing.cancel_at_period_end
                ? `Reverts to Free on ${new Date(billing.current_period_end).toLocaleDateString()}`
                : `Renews ${new Date(billing.current_period_end).toLocaleDateString()}`}
            </p>
            {isOwner && billing.plan.code !== 'free' && !billing.cancel_at_period_end && (
              <button
                type="button"
                onClick={handleCancel}
                disabled={cancelling}
                className="mt-3 text-xs font-semibold text-rose-600 hover:underline disabled:opacity-50"
              >
                {cancelling ? 'Scheduling...' : 'Cancel at period end'}
              </button>
            )}
          </article>

          <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="flex items-center justify-between text-slate-500">
              <span className="text-xs font-semibold uppercase tracking-wide">AI Credits</span>
              <Sparkles className="h-4 w-4 text-indigo-500" />
            </div>
            <p className="mt-2 text-2xl font-bold text-slate-900">
              {usage.credits_balance.toLocaleString()}{' '}
              <span className="text-sm font-normal text-slate-400">
                / {usage.credits_allocated.toLocaleString()}
              </span>
            </p>
            <div className="mt-2 h-2 rounded-full bg-slate-100">
              <div
                className="h-2 rounded-full bg-indigo-600"
                style={{ width: `${creditsPct}%` }}
              />
            </div>
          </article>

          <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
            <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Projects &amp; Seats
            </span>
            <p className="mt-2 text-sm font-semibold text-slate-900">
              Projects: {usage.projects_used} / {usage.projects_limit ?? '∞'}
            </p>
            <div className="mt-1 h-1.5 rounded-full bg-slate-100">
              <div
                className="h-1.5 rounded-full bg-slate-700"
                style={{ width: `${usagePercent(usage.projects_used, usage.projects_limit)}%` }}
              />
            </div>
            <p className="mt-3 text-sm font-semibold text-slate-900">
              Members: {usage.members_used} / {usage.members_limit ?? '∞'}
            </p>
            <div className="mt-1 h-1.5 rounded-full bg-slate-100">
              <div
                className="h-1.5 rounded-full bg-slate-700"
                style={{ width: `${usagePercent(usage.members_used, usage.members_limit)}%` }}
              />
            </div>
          </article>

          <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="flex items-center justify-between text-slate-500">
              <span className="text-xs font-semibold uppercase tracking-wide">Feedback / mo</span>
              <Zap className="h-4 w-4 text-emerald-500" />
            </div>
            <p className="mt-2 text-2xl font-bold text-slate-900">
              {usage.feedback_this_month.toLocaleString()}{' '}
              <span className="text-sm font-normal text-slate-400">
                / {usage.feedback_monthly_limit ? usage.feedback_monthly_limit.toLocaleString() : '∞'}
              </span>
            </p>
            <div className="mt-2 h-2 rounded-full bg-slate-100">
              <div
                className="h-2 rounded-full bg-emerald-500"
                style={{
                  width: `${usagePercent(usage.feedback_this_month, usage.feedback_monthly_limit)}%`,
                }}
              />
            </div>
          </article>
        </section>
      )}

      <section className="space-y-3">
        <h2 className="text-base font-semibold text-slate-900">Available plans</h2>
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
          {plans.map((plan) => {
            const isCurrent = billing?.plan.code === plan.code;
            const isPaid = plan.code !== 'free';
            return (
              <div
                key={plan.code}
                className={`flex flex-col rounded-xl border bg-white p-5 shadow-xs ${
                  isCurrent ? 'border-indigo-600 ring-1 ring-indigo-600/20' : 'border-slate-200'
                }`}
              >
                <div className="flex items-center justify-between">
                  <h3 className="text-base font-semibold text-slate-900">{plan.name}</h3>
                  {isCurrent && (
                    <span className="rounded-full bg-indigo-50 px-2 py-0.5 text-[11px] font-semibold text-indigo-700">
                      Current
                    </span>
                  )}
                </div>
                <p className="mt-2 text-2xl font-bold text-slate-900">
                  {formatPlanPrice(plan, currency)}
                  <span className="text-xs font-normal text-slate-500"> / mo</span>
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  {plan.monthly_ai_credits.toLocaleString()} external AI credits / mo
                </p>

                <ul className="mt-4 flex-1 space-y-2 text-xs text-slate-600">
                  {plan.features.map((f) => (
                    <li key={f} className="flex items-start gap-2">
                      <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-600" />
                      <span>{f}</span>
                    </li>
                  ))}
                </ul>

                {isPaid && canManageOrg && !isCurrent && (
                  <button
                    type="button"
                    disabled={busyPlan !== null}
                    onClick={() => void handleUpgrade(plan.code as PaidPlanCode)}
                    className="mt-5 w-full rounded-lg bg-indigo-600 px-3 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
                  >
                    {busyPlan === plan.code ? 'Opening Razorpay...' : `Upgrade to ${plan.name}`}
                  </button>
                )}
              </div>
            );
          })}
        </div>
      </section>

      {canManageOrg && (
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="mb-4 text-sm font-semibold text-slate-900">Credit &amp; token ledger</h2>
          {ledger.length === 0 ? (
            <p className="text-sm text-slate-500">No credit ledger entries yet.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-100 uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="py-2 pr-4">Date</th>
                    <th className="py-2 pr-4">Type</th>
                    <th className="py-2 pr-4">Description</th>
                    <th className="py-2 pr-4">Provider</th>
                    <th className="py-2 pr-4 text-right">Tokens</th>
                    <th className="py-2 pr-4 text-right">Credits</th>
                    <th className="py-2 text-right">Balance</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {ledger.map((entry) => (
                    <tr key={entry.id}>
                      <td className="py-2 pr-4 text-slate-500">
                        {new Date(entry.created_at).toLocaleString()}
                      </td>
                      <td className="py-2 pr-4 font-semibold uppercase text-slate-700">
                        {entry.entry_type}
                      </td>
                      <td className="py-2 pr-4 text-slate-700">{entry.description}</td>
                      <td className="py-2 pr-4 text-slate-500">{entry.provider ?? '—'}</td>
                      <td className="py-2 pr-4 text-right text-slate-500">
                        {entry.total_tokens !== null ? entry.total_tokens.toLocaleString() : '—'}
                      </td>
                      <td
                        className={`py-2 pr-4 text-right font-semibold ${
                          entry.credits_delta < 0 ? 'text-rose-600' : 'text-emerald-600'
                        }`}
                      >
                        {entry.credits_delta > 0 ? `+${entry.credits_delta}` : entry.credits_delta}
                      </td>
                      <td className="py-2 text-right font-medium text-slate-900">
                        {entry.balance_after.toLocaleString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </main>
  );
}
