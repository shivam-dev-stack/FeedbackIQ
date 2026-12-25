'use client';

import React, { useEffect, useState, type FormEvent } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  Download,
  MessageSquareText,
  Plus,
  Search,
  Trash2,
} from 'lucide-react';
import {
  deleteFeedback,
  listFeedback,
  submitManualFeedback,
  type FeedbackItem,
  type FeedbackSourceType,
} from '@/lib/feedbackApi';
import { useWorkspace } from '@/components/dashboard/WorkspaceContext';

export default function FeedbackPage() {
  const { activeOrg, activeProject, activeRole, canManageProjects, isLoading } = useWorkspace();
  const canWrite = activeRole === 'owner' || activeRole === 'admin' || activeRole === 'analyst';

  const [items, setItems] = useState<FeedbackItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [search, setSearch] = useState('');
  const [sourceType, setSourceType] = useState<FeedbackSourceType | ''>('');
  const [reloadTick, setReloadTick] = useState(0);
  const [loadingList, setLoadingList] = useState(false);

  const [text, setText] = useState('');
  const [customerName, setCustomerName] = useState('');
  const [rating, setRating] = useState('');
  const [externalId, setExternalId] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [notice, setNotice] = useState<{ type: 'error' | 'success'; text: string } | null>(null);

  useEffect(() => {
    if (!activeOrg || !activeProject) return;
    let cancelled = false;
    (async () => {
      try {
        const res = await listFeedback(activeProject.id, activeOrg.organization_id, {
          page,
          pageSize: 20,
          search,
          sourceType,
        });
        if (cancelled) return;
        setItems(res.items);
        setTotal(res.total);
        setTotalPages(res.total_pages);
      } catch (err) {
        if (!cancelled) {
          setNotice({
            type: 'error',
            text: err instanceof Error ? err.message : 'Unable to load feedback.',
          });
        }
      } finally {
        if (!cancelled) setLoadingList(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [activeOrg, activeProject, page, search, sourceType, reloadTick]);

  const handleManualSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!activeOrg || !activeProject || !canWrite || !text.trim()) return;
    setNotice(null);
    setSubmitting(true);
    try {
      const parsedRating = rating.trim() ? Number(rating) : null;
      const res = await submitManualFeedback(activeProject.id, activeOrg.organization_id, {
        feedback_text: text.trim(),
        customer_name: customerName.trim() || null,
        external_id: externalId.trim() || null,
        rating: parsedRating,
      });
      setText('');
      setCustomerName('');
      setRating('');
      setExternalId('');
      setPage(1);
      setReloadTick((t) => t + 1);
      setNotice({
        type: 'success',
        text: res.duplicate
          ? 'Identical feedback already exists (skipped duplicate).'
          : 'Feedback record added.',
      });
    } catch (err) {
      setNotice({
        type: 'error',
        text: err instanceof Error ? err.message : 'Unable to submit feedback.',
      });
    } finally {
      setSubmitting(false);
    }
  };

  const handleDelete = async (id: string) => {
    if (!activeOrg || !activeProject || !canManageProjects) return;
    setDeletingId(id);
    setNotice(null);
    try {
      await deleteFeedback(activeProject.id, id, activeOrg.organization_id);
      setReloadTick((t) => t + 1);
      setNotice({ type: 'success', text: 'Feedback record deleted.' });
    } catch (err) {
      setNotice({
        type: 'error',
        text: err instanceof Error ? err.message : 'Unable to delete feedback.',
      });
    } finally {
      setDeletingId(null);
    }
  };

  const handleExport = async (format: 'csv' | 'json') => {
    if (!activeOrg || !activeProject) return;
    setNotice(null);
    try {
      const response = await fetch(
        `/api/projects/${encodeURIComponent(activeProject.id)}/feedback-export?format=${format}`,
        {
          method: 'GET',
          credentials: 'include',
          headers: { 'X-Organization-Id': activeOrg.organization_id },
        }
      );
      if (!response.ok) {
        throw new Error(`Export failed (status ${response.status})`);
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `feedback-${activeProject.id}.${format}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setNotice({
        type: 'error',
        text: err instanceof Error ? err.message : 'Unable to export feedback.',
      });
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
          <MessageSquareText className="mx-auto h-8 w-8 text-slate-300" />
          <h1 className="mt-3 text-lg font-semibold text-slate-900">Select a project</h1>
          <p className="mt-1 text-sm text-slate-500">
            Choose or create a project from the sidebar to explore or submit feedback.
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
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-slate-900">Feedback</h1>
          <p className="mt-1 text-sm text-slate-500">
            Browse imported, manual, and API feedback records. Raw feedback text is immutable.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => void handleExport('csv')}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" /> CSV
          </button>
          <button
            type="button"
            onClick={() => void handleExport('json')}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" /> JSON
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

      {canWrite && (
        <form
          onSubmit={handleManualSubmit}
          className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
        >
          <h2 className="text-sm font-semibold text-slate-900">Add manual feedback</h2>
          <textarea
            rows={3}
            required
            maxLength={20000}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Paste raw customer feedback, review, or support quote..."
            className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
          />
          <div className="grid gap-3 sm:grid-cols-4">
            <input
              type="text"
              value={customerName}
              maxLength={255}
              onChange={(e) => setCustomerName(e.target.value)}
              placeholder="Customer name (optional)"
              className="rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
            <input
              type="text"
              value={externalId}
              maxLength={255}
              onChange={(e) => setExternalId(e.target.value)}
              placeholder="External ID (optional)"
              className="rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
            <input
              type="number"
              min={0}
              max={5}
              step="0.5"
              value={rating}
              onChange={(e) => setRating(e.target.value)}
              placeholder="Rating 0–5 (optional)"
              className="rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
            <button
              type="submit"
              disabled={submitting}
              className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
            >
              <Plus className="h-4 w-4" />
              {submitting ? 'Saving...' : 'Add feedback'}
            </button>
          </div>
        </form>
      )}

      <section className="rounded-xl border border-slate-200 bg-white shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-3.5">
          <p className="text-sm font-semibold text-slate-900">
            {total} {total === 1 ? 'record' : 'records'}
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Filter by source"
              value={sourceType}
              onChange={(e) => {
                setSourceType(e.target.value as FeedbackSourceType | '');
                setPage(1);
              }}
              className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm"
            >
              <option value="">All sources</option>
              <option value="document">Document import</option>
              <option value="manual">Manual</option>
              <option value="api">API</option>
            </select>
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <input
                type="search"
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
                placeholder="Search feedback..."
                className="w-56 rounded-lg border border-slate-200 py-1.5 pl-9 pr-3 text-sm"
              />
            </div>
          </div>
        </div>

        {loadingList ? (
          <div className="p-8 text-center text-sm text-slate-500">Loading feedback...</div>
        ) : items.length === 0 ? (
          <div className="p-12 text-center">
            <MessageSquareText className="mx-auto h-8 w-8 text-slate-300" />
            <p className="mt-2 text-sm font-semibold text-slate-700">No feedback records found</p>
            <p className="mt-1 text-xs text-slate-500">
              Submit manual feedback above or upload a CSV/XLSX file from the Imports page.
            </p>
          </div>
        ) : (
          <ul className="divide-y divide-slate-100">
            {items.map((item) => (
              <li key={item.id} className="flex items-start justify-between gap-4 px-5 py-4">
                <div className="min-w-0 flex-1 space-y-1.5">
                  <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
                    <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-semibold uppercase text-slate-600">
                      {item.source_type}
                    </span>
                    {item.customer_name && (
                      <span className="font-medium text-slate-700">{item.customer_name}</span>
                    )}
                    {item.rating !== null && (
                      <span className="font-semibold text-amber-600">
                        ★ {Number(item.rating).toFixed(1)}
                      </span>
                    )}
                    {item.external_id && <span>ID: {item.external_id}</span>}
                  </div>
                  <p className="whitespace-pre-wrap text-sm leading-6 text-slate-800">
                    {item.feedback_text}
                  </p>
                </div>
                {canManageProjects && (
                  <button
                    type="button"
                    disabled={deletingId === item.id}
                    onClick={() => handleDelete(item.id)}
                    className="shrink-0 rounded-lg border border-rose-200 p-1.5 text-rose-600 hover:bg-rose-50 disabled:opacity-50"
                    aria-label="Delete feedback record"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}

        {totalPages > 1 && (
          <div className="flex items-center justify-between border-t border-slate-100 px-5 py-3 text-xs text-slate-600">
            <span>
              Page {page} of {totalPages}
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 hover:bg-slate-50 disabled:opacity-40"
              >
                <ChevronLeft className="h-3.5 w-3.5" /> Prev
              </button>
              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 hover:bg-slate-50 disabled:opacity-40"
              >
                Next <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        )}
      </section>
    </main>
  );
}
