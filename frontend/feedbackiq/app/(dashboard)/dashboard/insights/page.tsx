'use client';

import React, { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { BarChart3, Play, RefreshCw, Sparkles, TrendingDown, TrendingUp } from 'lucide-react';
import {
  getProjectAnalytics,
  listAnalysisRuns,
  triggerAnalysisRun,
} from '@/lib/analyticsApi';
import { queryKeys } from '@/lib/queryKeys';
import { useWorkspace } from '@/components/dashboard/WorkspaceContext';

const DIRECTION_STYLE: Record<string, string> = {
  rising: 'bg-rose-50 text-rose-700',
  new: 'bg-indigo-50 text-indigo-700',
  falling: 'bg-emerald-50 text-emerald-700',
  stable: 'bg-slate-100 text-slate-600',
};

export default function InsightsPage() {
  const { activeOrg, activeProject, activeRole, isLoading } = useWorkspace();
  const canRun = activeRole === 'owner' || activeRole === 'admin' || activeRole === 'analyst';

  const queryClient = useQueryClient();
  const [reprocess, setReprocess] = useState(false);
  const [starting, setStarting] = useState(false);
  const [notice, setNotice] = useState<{ type: 'error' | 'success'; text: string } | null>(null);

  const orgId = activeOrg?.organization_id ?? '';
  const projectId = activeProject?.id ?? '';
  const hasContext = Boolean(orgId && projectId);

  const runsQuery = useQuery({
    queryKey: queryKeys.analysisRuns(orgId, projectId),
    queryFn: () => listAnalysisRuns(projectId, orgId),
    enabled: hasContext,
    refetchInterval: (query) => {
      const data = query.state.data;
      return data?.some((r) => r.status === 'queued' || r.status === 'running') ? 2500 : false;
    },
  });

  const analyticsQuery = useQuery({
    queryKey: queryKeys.projectAnalytics(orgId, projectId),
    queryFn: () => getProjectAnalytics(projectId, orgId),
    enabled: hasContext,
    refetchInterval: () => {
      const data = runsQuery.data;
      return data?.some((r) => r.status === 'queued' || r.status === 'running') ? 2500 : false;
    },
  });

  const analytics = analyticsQuery.data ?? null;

  const handleRefresh = () => {
    if (!hasContext) return;
    void queryClient.invalidateQueries({ queryKey: queryKeys.projectAnalytics(orgId, projectId) });
    void queryClient.invalidateQueries({ queryKey: queryKeys.analysisRuns(orgId, projectId) });
  };

  const handleRunAnalysis = async () => {
    if (!activeOrg || !activeProject || !canRun) return;
    setStarting(true);
    setNotice(null);
    try {
      await triggerAnalysisRun(activeProject.id, activeOrg.organization_id, {
        reprocess_existing: reprocess,
      });
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.analysisRuns(orgId, projectId) }),
        queryClient.invalidateQueries({ queryKey: queryKeys.projectAnalytics(orgId, projectId) }),
        queryClient.invalidateQueries({ queryKey: queryKeys.orgAnalytics(orgId) }),
      ]);
      setNotice({ type: 'success', text: 'Analysis run queued.' });
    } catch (err) {
      setNotice({
        type: 'error',
        text: err instanceof Error ? err.message : 'Unable to start analysis run.',
      });
    } finally {
      setStarting(false);
    }
  };

  if (isLoading) {
    return (
      <main className="mx-auto max-w-6xl px-5 py-8 sm:px-8">
        <div className="h-8 w-48 animate-pulse rounded-lg bg-slate-200" />
      </main>
    );
  }

  if (!activeProject) {
    return (
      <main className="mx-auto max-w-6xl px-5 py-8 sm:px-8">
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-12 text-center">
          <BarChart3 className="mx-auto h-8 w-8 text-slate-300" />
          <h1 className="mt-3 text-lg font-semibold text-slate-900">Select a project</h1>
          <p className="mt-1 text-sm text-slate-500">
            Choose a project from the sidebar to run analysis and view insights.
          </p>
        </div>
      </main>
    );
  }

  const maxVol = Math.max(1, ...(analytics?.volume_by_day.map((v) => v.count) ?? [1]));
  const sc = analytics?.sentiment_counts ?? { positive: 0, neutral: 0, negative: 0, mixed: 0 };
  const analyzed = analytics?.analyzed_feedback ?? 0;
  const pct = (n: number) => (analyzed > 0 ? `${Math.round((n / analyzed) * 100)}%` : '0%');

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-5 py-8 sm:px-8">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
            {activeProject.name}
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-slate-900">Insights</h1>
          <p className="mt-1 text-sm text-slate-500">
            Sentiment breakdown, feedback volume trends, pain points, and semantic clusters.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={handleRefresh}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
          {canRun && (
            <>
              <label className="inline-flex items-center gap-1.5 text-xs text-slate-600">
                <input
                  type="checkbox"
                  checked={reprocess}
                  onChange={(e) => setReprocess(e.target.checked)}
                  className="rounded border-slate-300 text-indigo-600"
                />
                Reprocess cache
              </label>
              <button
                type="button"
                disabled={starting}
                onClick={handleRunAnalysis}
                className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
              >
                <Play className="h-4 w-4" />
                {starting ? 'Starting...' : 'Run analysis'}
              </button>
            </>
          )}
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

      {/* Executive Summary (clearly labeled model-generated vs verified counts) */}
      {analytics?.executive_summary && (
        <section className="rounded-xl border border-indigo-100 bg-indigo-50/50 p-5">
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <Sparkles className="h-4 w-4 text-indigo-600" />
            <h2 className="text-sm font-semibold text-slate-900">Executive summary</h2>
            <span className="rounded-full bg-indigo-100 px-2 py-0.5 text-[10px] font-semibold uppercase text-indigo-700">
              Model-generated
            </span>
            {analytics.latest_run && (
              <span className="text-xs text-slate-500">
                {analytics.latest_run.model_provider} / {analytics.latest_run.model_name} · cache
                hits: {analytics.latest_run.cache_hits}, misses:{' '}
                {analytics.latest_run.cache_misses}
              </span>
            )}
          </div>
          <p className="text-sm leading-6 text-slate-800">{analytics.executive_summary}</p>
        </section>
      )}

      {/* Metrics Row */}
      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <p className="text-xs font-semibold uppercase text-slate-500">Total records</p>
          <p className="mt-2 text-2xl font-bold text-slate-900">{analytics?.total_feedback ?? 0}</p>
          <p className="text-[11px] text-slate-400">Verified DB count</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <p className="text-xs font-semibold uppercase text-slate-500">Analyzed</p>
          <p className="mt-2 text-2xl font-bold text-slate-900">{analyzed}</p>
          <p className="text-[11px] text-slate-400">Latest completed run</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <p className="text-xs font-semibold uppercase text-slate-500">Avg rating</p>
          <p className="mt-2 text-2xl font-bold text-slate-900">
            {analytics?.average_rating !== null && analytics?.average_rating !== undefined
              ? `${analytics.average_rating.toFixed(2)} / 5`
              : '—'}
          </p>
          <p className="text-[11px] text-slate-400">Verified rating avg</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <p className="text-xs font-semibold uppercase text-slate-500">Open recs</p>
          <p className="mt-2 text-2xl font-bold text-slate-900">
            {analytics?.open_recommendations ?? 0}
          </p>
          <p className="text-[11px] text-slate-400">Evidence-linked</p>
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-3">
        {/* Volume by Day */}
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs lg:col-span-2">
          <h2 className="text-sm font-semibold text-slate-900">Feedback volume by day</h2>
          <p className="mt-0.5 text-xs text-slate-500">Up to last 30 active days</p>
          {!analytics || analytics.volume_by_day.length === 0 ? (
            <div className="mt-8 rounded-lg border border-dashed border-slate-200 p-8 text-center text-xs text-slate-500">
              No feedback records recorded yet.
            </div>
          ) : (
            <div className="mt-6 flex h-44 items-end gap-1.5 overflow-x-auto pb-2">
              {analytics.volume_by_day.map((point) => (
                <div
                  key={point.date}
                  className="flex min-w-7 flex-1 flex-col items-center gap-1"
                  title={`${point.date}: ${point.count}`}
                >
                  <span className="text-[10px] font-semibold text-slate-600">{point.count}</span>
                  <div className="flex h-32 w-full items-end">
                    <div
                      className="w-full rounded-t-sm bg-indigo-500"
                      style={{ height: `${Math.max(8, (point.count / maxVol) * 100)}%` }}
                    />
                  </div>
                  <span className="text-[10px] text-slate-400">{point.date.slice(5)}</span>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Sentiment Distribution */}
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="text-sm font-semibold text-slate-900">Sentiment</h2>
          <div className="mt-4 space-y-3">
            {[
              { label: 'Positive', value: sc.positive, color: 'bg-emerald-500' },
              { label: 'Neutral', value: sc.neutral, color: 'bg-slate-400' },
              { label: 'Mixed', value: sc.mixed, color: 'bg-amber-400' },
              { label: 'Negative', value: sc.negative, color: 'bg-rose-500' },
            ].map((row) => (
              <div key={row.label}>
                <div className="mb-1 flex justify-between text-xs">
                  <span className="text-slate-600">{row.label}</span>
                  <span className="font-semibold text-slate-900">
                    {row.value} ({pct(row.value)})
                  </span>
                </div>
                <div className="h-2 rounded-full bg-slate-100">
                  <div className={`h-2 rounded-full ${row.color}`} style={{ width: pct(row.value) }} />
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        {/* Top Topics */}
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="text-sm font-semibold text-slate-900">Top topics</h2>
          {!analytics || analytics.top_topics.length === 0 ? (
            <p className="mt-4 text-xs text-slate-500">Run analysis to extract topics.</p>
          ) : (
            <ul className="mt-3 space-y-2">
              {analytics.top_topics.map((t) => (
                <li key={t.topic} className="flex items-center justify-between text-sm">
                  <span className="capitalize text-slate-700">{t.topic.replace('_', ' ')}</span>
                  <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-700">
                    {t.count}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>

        {/* Customer Pain Points */}
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="text-sm font-semibold text-slate-900">Customer pain points</h2>
          {!analytics || analytics.pain_points.length === 0 ? (
            <p className="mt-4 text-xs text-slate-500">No recurring negative terms detected yet.</p>
          ) : (
            <ul className="mt-3 space-y-2">
              {analytics.pain_points.map((p) => (
                <li key={p.term} className="flex items-center justify-between text-sm">
                  <span className="text-slate-700">{p.term}</span>
                  <span className="rounded-full bg-rose-50 px-2 py-0.5 text-xs font-semibold text-rose-700">
                    {p.count}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>

        {/* Emerging Issues / Trends */}
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="text-sm font-semibold text-slate-900">Topic trends</h2>
          {!analytics || analytics.emerging_issues.length === 0 ? (
            <p className="mt-4 text-xs text-slate-500">No trend snapshots yet.</p>
          ) : (
            <ul className="mt-3 space-y-2.5">
              {analytics.emerging_issues.slice(0, 8).map((tr) => (
                <li key={tr.id} className="flex items-center justify-between gap-2 text-xs">
                  <span className="truncate font-medium capitalize text-slate-800">
                    {tr.topic.replace('_', ' ')} ({tr.current_count} vs {tr.previous_count})
                  </span>
                  <span
                    className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-semibold uppercase ${
                      DIRECTION_STYLE[tr.direction] ?? 'bg-slate-100 text-slate-600'
                    }`}
                  >
                    {tr.direction === 'rising' && <TrendingUp className="h-3 w-3" />}
                    {tr.direction === 'falling' && <TrendingDown className="h-3 w-3" />}
                    {tr.direction}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      {/* Clusters */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <h2 className="text-sm font-semibold text-slate-900">Semantic clusters</h2>
        {!analytics || analytics.clusters.length === 0 ? (
          <p className="mt-3 text-xs text-slate-500">No clusters generated yet.</p>
        ) : (
          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {analytics.clusters.map((cluster) => (
              <div key={cluster.id} className="rounded-lg border border-slate-200 bg-slate-50/60 p-4">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="truncate text-sm font-semibold text-slate-900">{cluster.label}</h3>
                  <span className="shrink-0 rounded-full bg-white px-2 py-0.5 text-[11px] font-semibold text-slate-600">
                    {cluster.feedback_count}
                  </span>
                </div>
                {cluster.keywords.length > 0 && (
                  <p className="mt-1.5 text-xs text-slate-500">
                    Keywords: {cluster.keywords.join(', ')}
                  </p>
                )}
              </div>
            ))}
          </div>
        )}
      </section>
    </main>
  );
}
