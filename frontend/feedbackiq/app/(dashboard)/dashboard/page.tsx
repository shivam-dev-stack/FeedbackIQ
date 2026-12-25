'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import {
  BarChart3,
  Building2,
  FolderKanban,
  Lightbulb,
  MessageSquareText,
  Plus,
} from 'lucide-react';
import {
  getOrganizationAnalytics,
  type OrganizationAnalytics,
} from '@/lib/analyticsApi';
import { useWorkspace } from '@/components/dashboard/WorkspaceContext';

export default function Dashboard() {
  const {
    user,
    activeOrg,
    activeRole,
    activeProject,
    isLoading,
    canManageProjects,
  } = useWorkspace();

  const [orgAnalytics, setOrgAnalytics] = useState<OrganizationAnalytics | null>(null);
  const [analyticsError, setAnalyticsError] = useState<string | null>(null);

  useEffect(() => {
    if (!activeOrg) return;
    let cancelled = false;
    getOrganizationAnalytics(activeOrg.organization_id)
      .then((data) => {
        if (!cancelled) {
          setOrgAnalytics(data);
          setAnalyticsError(null);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setAnalyticsError(
            err instanceof Error ? err.message : 'Unable to load organization analytics.'
          );
        }
      });
    return () => {
      cancelled = true;
    };
  }, [activeOrg]);

  if (isLoading) {
    return (
      <main className="mx-auto max-w-6xl space-y-6 px-5 py-8 sm:px-8">
        <div className="h-9 w-64 animate-pulse rounded-lg bg-slate-200" />
        <div className="grid gap-4 sm:grid-cols-4">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="h-28 animate-pulse rounded-xl bg-slate-200" />
          ))}
        </div>
      </main>
    );
  }

  const sc = orgAnalytics?.sentiment_counts ?? { positive: 0, neutral: 0, negative: 0, mixed: 0 };
  const totalSent = sc.positive + sc.neutral + sc.negative + sc.mixed;
  const pct = (n: number) => (totalSent > 0 ? `${Math.round((n / totalSent) * 100)}%` : '0%');

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-5 py-8 sm:px-8">
      <header className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
            {activeOrg ? `${activeOrg.organization_name} · ${activeRole}` : 'Workspace'}
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
            Welcome{user?.full_name ? `, ${user.full_name}` : ''}
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Organization-wide customer feedback intelligence backed by real records.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Link
            href="/dashboard/insights"
            className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
          >
            <BarChart3 className="h-4 w-4" /> Insights
          </Link>
          {canManageProjects && (
            <Link
              href="/dashboard/projects"
              className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-3.5 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
            >
              <Plus className="h-4 w-4" /> New project
            </Link>
          )}
        </div>
      </header>

      {analyticsError && (
        <div
          role="alert"
          className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
        >
          {analyticsError}
        </div>
      )}

      <section aria-label="Organization KPIs" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between text-slate-500">
            <span className="text-xs font-semibold uppercase tracking-wide">Total feedback</span>
            <MessageSquareText className="h-4 w-4" />
          </div>
          <p className="mt-3 text-3xl font-bold tracking-tight text-slate-900">
            {orgAnalytics ? orgAnalytics.total_feedback.toLocaleString() : '—'}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {orgAnalytics ? `${orgAnalytics.analyzed_feedback} analyzed` : 'Loading...'}
          </p>
        </article>

        <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between text-slate-500">
            <span className="text-xs font-semibold uppercase tracking-wide">Average rating</span>
            <BarChart3 className="h-4 w-4" />
          </div>
          <p className="mt-3 text-3xl font-bold tracking-tight text-slate-900">
            {orgAnalytics?.average_rating !== null && orgAnalytics?.average_rating !== undefined
              ? `${orgAnalytics.average_rating.toFixed(2)} / 5`
              : '—'}
          </p>
          <p className="mt-1 text-xs text-slate-500">Weighted across rated records</p>
        </article>

        <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between text-slate-500">
            <span className="text-xs font-semibold uppercase tracking-wide">Projects</span>
            <FolderKanban className="h-4 w-4" />
          </div>
          <p className="mt-3 text-3xl font-bold tracking-tight text-slate-900">
            {orgAnalytics ? orgAnalytics.project_count : '—'}
          </p>
          <p className="mt-1 truncate text-xs text-slate-500">
            Active: {activeProject ? activeProject.name : 'None'}
          </p>
        </article>

        <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between text-slate-500">
            <span className="text-xs font-semibold uppercase tracking-wide">
              Open recommendations
            </span>
            <Lightbulb className="h-4 w-4" />
          </div>
          <p className="mt-3 text-3xl font-bold tracking-tight text-slate-900">
            {orgAnalytics ? orgAnalytics.open_recommendations : '—'}
          </p>
          <Link
            href="/dashboard/recommendations"
            className="mt-1 inline-block text-xs font-semibold text-indigo-600 hover:text-indigo-700"
          >
            Explore evidence →
          </Link>
        </article>
      </section>

      <section className="grid gap-6 lg:grid-cols-3">
        <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Projects breakdown</h2>
            <Link
              href="/dashboard/projects"
              className="text-xs font-semibold text-indigo-600 hover:text-indigo-700"
            >
              Manage →
            </Link>
          </div>
          {!orgAnalytics || orgAnalytics.projects.length === 0 ? (
            <div className="rounded-lg border border-dashed border-slate-200 p-8 text-center">
              <Building2 className="mx-auto h-6 w-6 text-slate-300" />
              <p className="mt-2 text-sm font-medium text-slate-700">No projects yet</p>
              <p className="mt-1 text-xs text-slate-500">
                Create a project and upload feedback to unlock analytics.
              </p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-100 text-xs font-semibold uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="py-2 pr-4">Project</th>
                    <th className="py-2 pr-4 text-right">Feedback</th>
                    <th className="py-2 pr-4 text-right">Avg rating</th>
                    <th className="py-2 text-right">Open recs</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {orgAnalytics.projects.map((p) => (
                    <tr key={p.project_id}>
                      <td className="py-2.5 pr-4 font-medium text-slate-900">{p.project_name}</td>
                      <td className="py-2.5 pr-4 text-right text-slate-600">{p.total_feedback}</td>
                      <td className="py-2.5 pr-4 text-right text-slate-600">
                        {p.average_rating !== null ? p.average_rating.toFixed(2) : '—'}
                      </td>
                      <td className="py-2.5 text-right text-slate-600">{p.open_recommendations}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </article>

        <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="text-sm font-semibold text-slate-900">Sentiment distribution</h2>
          <p className="mt-0.5 text-xs text-slate-500">
            {totalSent > 0
              ? `Based on ${totalSent} model-analyzed record(s)`
              : 'Run analysis to populate sentiment'}
          </p>
          <div className="mt-5 space-y-4">
            {[
              { label: 'Positive', value: sc.positive, color: 'bg-emerald-500' },
              { label: 'Neutral', value: sc.neutral, color: 'bg-slate-400' },
              { label: 'Mixed', value: sc.mixed, color: 'bg-amber-400' },
              { label: 'Negative', value: sc.negative, color: 'bg-rose-500' },
            ].map((row) => (
              <div key={row.label}>
                <div className="mb-1 flex justify-between text-xs">
                  <span className="font-medium text-slate-600">{row.label}</span>
                  <span className="font-semibold text-slate-900">
                    {row.value} ({pct(row.value)})
                  </span>
                </div>
                <div className="h-2 rounded-full bg-slate-100">
                  <div
                    className={`h-2 rounded-full ${row.color}`}
                    style={{ width: pct(row.value) }}
                  />
                </div>
              </div>
            ))}
          </div>
        </article>
      </section>
    </main>
  );
}
