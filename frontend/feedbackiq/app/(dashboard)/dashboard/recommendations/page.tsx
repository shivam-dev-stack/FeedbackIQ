'use client';

import React, { useEffect, useState } from 'react';
import { Lightbulb, RefreshCw, ShieldAlert } from 'lucide-react';
import {
  getRecommendationDetail,
  listRecommendations,
  updateRecommendationStatus,
  type RecommendationItem,
  type RecommendationPriority,
  type RecommendationStatus,
} from '@/lib/analyticsApi';
import { useWorkspace } from '@/components/dashboard/WorkspaceContext';

const PRIORITY_BADGE: Record<string, string> = {
  critical: 'bg-rose-100 text-rose-800',
  high: 'bg-amber-100 text-amber-800',
  medium: 'bg-indigo-100 text-indigo-800',
  low: 'bg-slate-100 text-slate-700',
};

const EVIDENCE_BADGE: Record<string, string> = {
  supporting: 'bg-rose-50 text-rose-700 border-rose-200',
  contradicting: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  contextual: 'bg-slate-50 text-slate-700 border-slate-200',
};

export default function RecommendationsPage() {
  const { activeOrg, activeProject, activeRole, isLoading } = useWorkspace();
  const canUpdate = activeRole === 'owner' || activeRole === 'admin' || activeRole === 'analyst';

  const [items, setItems] = useState<RecommendationItem[]>([]);
  const [statusFilter, setStatusFilter] = useState<RecommendationStatus | ''>('');
  const [priorityFilter, setPriorityFilter] = useState<RecommendationPriority | ''>('');
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<RecommendationItem | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [reloadTick, setReloadTick] = useState(0);
  const [notice, setNotice] = useState<{ type: 'error' | 'success'; text: string } | null>(null);

  useEffect(() => {
    if (!activeOrg || !activeProject) return;
    let cancelled = false;
    listRecommendations(activeProject.id, activeOrg.organization_id, {
      status: statusFilter,
      priority: priorityFilter,
    })
      .then((rows) => {
        if (!cancelled) {
          setItems(rows);
          if (rows.length > 0 && !rows.some((r) => r.id === selectedId)) {
            setSelectedId(rows[0].id);
          } else if (rows.length === 0) {
            setSelectedId(null);
            setDetail(null);
          }
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setNotice({
            type: 'error',
            text: err instanceof Error ? err.message : 'Unable to load recommendations.',
          });
        }
      });
    return () => {
      cancelled = true;
    };
  }, [activeOrg, activeProject, statusFilter, priorityFilter, reloadTick, selectedId]);

  useEffect(() => {
    if (!activeOrg || !activeProject || !selectedId) return;
    let cancelled = false;
    (async () => {
      try {
        const d = await getRecommendationDetail(
          activeProject.id,
          selectedId,
          activeOrg.organization_id
        );
        if (!cancelled) setDetail(d);
      } catch (err) {
        if (!cancelled) {
          setNotice({
            type: 'error',
            text: err instanceof Error ? err.message : 'Unable to load supporting evidence.',
          });
        }
      } finally {
        if (!cancelled) setDetailLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [activeOrg, activeProject, selectedId]);

  const handleStatusChange = async (recId: string, nextStatus: RecommendationStatus) => {
    if (!activeOrg || !activeProject || !canUpdate) return;
    setNotice(null);
    try {
      const updated = await updateRecommendationStatus(
        activeProject.id,
        recId,
        nextStatus,
        activeOrg.organization_id
      );
      setItems((prev) => prev.map((r) => (r.id === recId ? { ...r, status: updated.status } : r)));
      if (detail?.id === recId) {
        setDetail((prev) => (prev ? { ...prev, status: updated.status } : prev));
      }
      setNotice({ type: 'success', text: `Recommendation marked as ${nextStatus}.` });
    } catch (err) {
      setNotice({
        type: 'error',
        text: err instanceof Error ? err.message : 'Unable to update status.',
      });
    }
  };

  if (isLoading) {
    return (
      <main className="mx-auto max-w-6xl px-5 py-8 sm:px-8">
        <div className="h-8 w-56 animate-pulse rounded-lg bg-slate-200" />
      </main>
    );
  }

  if (!activeProject) {
    return (
      <main className="mx-auto max-w-6xl px-5 py-8 sm:px-8">
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-12 text-center">
          <Lightbulb className="mx-auto h-8 w-8 text-slate-300" />
          <h1 className="mt-3 text-lg font-semibold text-slate-900">Select a project</h1>
          <p className="mt-1 text-sm text-slate-500">
            Choose a project from the sidebar to review evidence-backed recommendations.
          </p>
        </div>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-5 py-8 sm:px-8">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
            {activeProject.name}
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-slate-900">
            Recommendations &amp; Evidence Explorer
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Every recommendation traces directly back to immutable customer feedback records.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Filter by status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as RecommendationStatus | '')}
            className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm"
          >
            <option value="">All statuses</option>
            <option value="open">Open</option>
            <option value="accepted">Accepted</option>
            <option value="implemented">Implemented</option>
            <option value="rejected">Rejected</option>
            <option value="archived">Archived</option>
          </select>
          <select
            aria-label="Filter by priority"
            value={priorityFilter}
            onChange={(e) => setPriorityFilter(e.target.value as RecommendationPriority | '')}
            className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm"
          >
            <option value="">All priorities</option>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </select>
          <button
            type="button"
            onClick={() => setReloadTick((t) => t + 1)}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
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

      {items.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-12 text-center">
          <Lightbulb className="mx-auto h-8 w-8 text-slate-300" />
          <p className="mt-2 text-sm font-semibold text-slate-700">No recommendations found</p>
          <p className="mt-1 text-xs text-slate-500">
            Run an analysis on the Insights page to generate evidence-backed recommendations.
          </p>
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Recommendation List */}
          <div className="space-y-3 lg:col-span-5">
            {items.map((rec) => {
              const active = rec.id === selectedId;
              return (
                <button
                  key={rec.id}
                  type="button"
                  onClick={() => {
                    setDetailLoading(true);
                    setSelectedId(rec.id);
                  }}
                  className={`w-full rounded-xl border p-4 text-left transition ${
                    active
                      ? 'border-indigo-500 bg-indigo-50/30 shadow-xs'
                      : 'border-slate-200 bg-white hover:border-slate-300'
                  }`}
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                        PRIORITY_BADGE[rec.priority ?? 'low'] ?? 'bg-slate-100 text-slate-700'
                      }`}
                    >
                      {rec.priority ?? 'low'}
                    </span>
                    <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-semibold uppercase text-slate-600">
                      {rec.status}
                    </span>
                    <span className="ml-auto text-[11px] font-medium text-slate-500">
                      {rec.evidence_count} supporting
                    </span>
                  </div>
                  <h2 className="mt-2 text-sm font-semibold text-slate-900">{rec.title}</h2>
                  {rec.confidence_score !== null && (
                    <p className="mt-1 text-xs text-slate-500">
                      Grounded confidence: {(rec.confidence_score * 100).toFixed(0)}%
                    </p>
                  )}
                </button>
              );
            })}
          </div>

          {/* Evidence Explorer Panel */}
          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs lg:col-span-7">
            {!detail || detailLoading ? (
              <p className="py-12 text-center text-sm text-slate-500">
                {detailLoading ? 'Loading supporting evidence...' : 'Select a recommendation'}
              </p>
            ) : (
              <div className="space-y-5">
                <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-4">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                          PRIORITY_BADGE[detail.priority ?? 'low'] ?? 'bg-slate-100 text-slate-700'
                        }`}
                      >
                        {detail.priority ?? 'low'}
                      </span>
                      {detail.is_model_generated && (
                        <span className="rounded-full bg-indigo-50 px-2 py-0.5 text-[10px] font-semibold uppercase text-indigo-700">
                          Model-generated
                        </span>
                      )}
                    </div>
                    <h2 className="mt-2 text-lg font-bold text-slate-900">{detail.title}</h2>
                  </div>
                  {canUpdate && (
                    <select
                      aria-label="Update recommendation status"
                      value={detail.status}
                      onChange={(e) =>
                        void handleStatusChange(
                          detail.id,
                          e.target.value as RecommendationStatus
                        )
                      }
                      className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700"
                    >
                      <option value="open">Open</option>
                      <option value="accepted">Accepted</option>
                      <option value="implemented">Implemented</option>
                      <option value="rejected">Rejected</option>
                      <option value="archived">Archived</option>
                    </select>
                  )}
                </div>

                <p className="text-sm leading-6 text-slate-700">{detail.description}</p>

                <div className="grid gap-3 rounded-lg bg-slate-50 p-3.5 text-xs sm:grid-cols-2">
                  <div>
                    <p className="font-semibold uppercase tracking-wide text-slate-500">
                      Observed impact
                    </p>
                    <p className="mt-1 text-slate-700">{detail.impact_estimation || '—'}</p>
                  </div>
                  <div>
                    <p className="font-semibold uppercase tracking-wide text-slate-500">
                      Grounded confidence
                    </p>
                    <p className="mt-1 text-slate-700">
                      {detail.confidence_score !== null
                        ? `${(detail.confidence_score * 100).toFixed(1)}% (${detail.evidence_count} supporting record(s))`
                        : '—'}
                    </p>
                  </div>
                </div>

                <div className="space-y-3">
                  <h3 className="text-sm font-semibold text-slate-900">
                    Linked evidence ({detail.evidence?.length ?? 0})
                  </h3>
                  {(detail.evidence ?? []).length === 0 ? (
                    <p className="text-xs text-slate-500">No linked records found.</p>
                  ) : (
                    <ul className="space-y-3">
                      {(detail.evidence ?? []).map((ev) => (
                        <li
                          key={ev.id}
                          className="rounded-lg border border-slate-200 bg-white p-3.5 text-sm"
                        >
                          <div className="mb-2 flex flex-wrap items-center gap-2 text-xs">
                            <span
                              className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase ${
                                EVIDENCE_BADGE[ev.evidence_type] ?? EVIDENCE_BADGE.contextual
                              }`}
                            >
                              {ev.evidence_type}
                            </span>
                            <span className="uppercase text-slate-500">{ev.source_type}</span>
                            {ev.customer_name && (
                              <span className="font-medium text-slate-700">
                                {ev.customer_name}
                              </span>
                            )}
                            {ev.rating !== null && (
                              <span className="font-semibold text-amber-600">
                                ★ {ev.rating.toFixed(1)}
                              </span>
                            )}
                            {ev.relevance_score !== null && (
                              <span className="ml-auto text-slate-500">
                                relevance {(ev.relevance_score * 100).toFixed(0)}%
                              </span>
                            )}
                          </div>
                          <p className="whitespace-pre-wrap text-sm leading-6 text-slate-800">
                            {ev.feedback_text}
                          </p>
                          {ev.rationale && (
                            <p className="mt-2 text-xs italic text-slate-500">{ev.rationale}</p>
                          )}
                          {(ev.pii_detected || ev.prompt_injection_flagged) && (
                            <div className="mt-2 flex flex-wrap gap-2 text-[11px] font-medium text-amber-700">
                              <ShieldAlert className="h-3.5 w-3.5" />
                              {ev.pii_detected && <span>PII detected (redacted for external AI)</span>}
                              {ev.prompt_injection_flagged && <span>Prompt-injection signal flagged</span>}
                            </div>
                          )}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            )}
          </section>
        </div>
      )}
    </main>
  );
}
