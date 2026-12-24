'use client';

import React, { useEffect, useState, type FormEvent } from 'react';
import { FileSpreadsheet, RefreshCw, Trash2, UploadCloud } from 'lucide-react';
import {
  deleteDocument,
  listDocuments,
  uploadDocument,
  type DocumentItem,
} from '@/lib/feedbackApi';
import { useWorkspace } from '@/components/dashboard/WorkspaceContext';

const STATUS_BADGE: Record<string, string> = {
  uploaded: 'bg-slate-100 text-slate-700',
  queued: 'bg-amber-50 text-amber-700',
  processing: 'bg-indigo-50 text-indigo-700',
  completed: 'bg-emerald-50 text-emerald-700',
  partially_completed: 'bg-amber-50 text-amber-800',
  failed: 'bg-rose-50 text-rose-700',
};

export default function ImportsPage() {
  const { activeOrg, activeProject, activeRole, canManageProjects, isLoading } = useWorkspace();
  const canWrite = activeRole === 'owner' || activeRole === 'admin' || activeRole === 'analyst';

  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [loadingDocs, setLoadingDocs] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [docName, setDocName] = useState('');
  const [uploading, setUploading] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [reloadTick, setReloadTick] = useState(0);
  const [notice, setNotice] = useState<{ type: 'error' | 'success'; text: string } | null>(null);

  useEffect(() => {
    if (!activeOrg || !activeProject) return;
    let cancelled = false;
    (async () => {
      try {
        const items = await listDocuments(activeProject.id, activeOrg.organization_id);
        if (!cancelled) setDocs(items);
      } catch (err) {
        if (!cancelled) {
          setNotice({
            type: 'error',
            text: err instanceof Error ? err.message : 'Unable to load imports.',
          });
        }
      } finally {
        if (!cancelled) setLoadingDocs(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [activeOrg, activeProject, reloadTick]);

  // Auto-poll while any document import is queued or processing.
  useEffect(() => {
    const hasActiveJob = docs.some((d) =>
      ['uploaded', 'queued', 'processing'].includes(d.latest_job?.status ?? d.status)
    );
    if (!hasActiveJob) return;
    const timer = setInterval(() => setReloadTick((t) => t + 1), 3000);
    return () => clearInterval(timer);
  }, [docs]);

  const handleUpload = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!activeOrg || !activeProject || !canWrite || !file) return;
    setNotice(null);
    setUploading(true);
    try {
      const res = await uploadDocument(
        activeProject.id,
        activeOrg.organization_id,
        file,
        docName || undefined
      );
      setFile(null);
      setDocName('');
      setReloadTick((t) => t + 1);
      setNotice({
        type: 'success',
        text: res.duplicate_file
          ? 'This exact file was already uploaded to this project.'
          : 'File uploaded and queued for background import.',
      });
    } catch (err) {
      setNotice({
        type: 'error',
        text: err instanceof Error ? err.message : 'Unable to upload file.',
      });
    } finally {
      setUploading(false);
    }
  };

  const handleDelete = async (doc: DocumentItem) => {
    if (!activeOrg || !activeProject || !canManageProjects) return;
    setDeletingId(doc.id);
    setNotice(null);
    try {
      await deleteDocument(activeProject.id, doc.id, activeOrg.organization_id);
      setReloadTick((t) => t + 1);
      setNotice({ type: 'success', text: `Deleted "${doc.name}".` });
    } catch (err) {
      setNotice({
        type: 'error',
        text: err instanceof Error ? err.message : 'Unable to delete document.',
      });
    } finally {
      setDeletingId(null);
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
          <UploadCloud className="mx-auto h-8 w-8 text-slate-300" />
          <h1 className="mt-3 text-lg font-semibold text-slate-900">Select a project</h1>
          <p className="mt-1 text-sm text-slate-500">
            Choose or create a project from the sidebar to upload CSV or XLSX files.
          </p>
        </div>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-5 py-8 sm:px-8">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
            {activeProject.name}
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-slate-900">Imports</h1>
          <p className="mt-1 text-sm text-slate-500">
            Upload CSV or XLSX feedback files to private tenant-isolated storage.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setReloadTick((t) => t + 1)}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </button>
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
          onSubmit={handleUpload}
          className="grid gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-xs sm:grid-cols-12"
        >
          <div className="sm:col-span-5">
            <label className="mb-1 block text-xs font-semibold text-slate-600">
              CSV or XLSX file (max 10 MB)
            </label>
            <input
              type="file"
              accept=".csv,.xlsx"
              required
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="block w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm file:mr-3 file:rounded-md file:border-0 file:bg-indigo-50 file:px-3 file:py-1 file:text-xs file:font-semibold file:text-indigo-700"
            />
          </div>
          <div className="sm:col-span-5">
            <label className="mb-1 block text-xs font-semibold text-slate-600">
              Import label (optional)
            </label>
            <input
              type="text"
              maxLength={255}
              value={docName}
              onChange={(e) => setDocName(e.target.value)}
              placeholder="e.g. Q4 App Store Reviews"
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
          <div className="flex items-end sm:col-span-2">
            <button
              type="submit"
              disabled={uploading || !file}
              className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
            >
              <UploadCloud className="h-4 w-4" />
              {uploading ? 'Uploading...' : 'Upload'}
            </button>
          </div>
        </form>
      )}

      <section className="rounded-xl border border-slate-200 bg-white shadow-xs">
        <div className="border-b border-slate-100 px-5 py-3.5">
          <h2 className="text-sm font-semibold text-slate-900">Import history</h2>
        </div>

        {loadingDocs && docs.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500">Loading imports...</div>
        ) : docs.length === 0 ? (
          <div className="p-12 text-center">
            <FileSpreadsheet className="mx-auto h-8 w-8 text-slate-300" />
            <p className="mt-2 text-sm font-semibold text-slate-700">No files imported yet</p>
            <p className="mt-1 text-xs text-slate-500">
              Supported columns: feedback_text / feedback / comment / message, rating,
              customer_name, external_id, feedback_date.
            </p>
          </div>
        ) : (
          <ul className="divide-y divide-slate-100">
            {docs.map((doc) => {
              const status = doc.latest_job?.status ?? doc.status;
              const errors = doc.latest_job?.error_details ?? [];
              return (
                <li key={doc.id} className="space-y-2 px-5 py-4">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="truncate text-sm font-semibold text-slate-900">
                          {doc.name}
                        </span>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[11px] font-semibold uppercase ${
                            STATUS_BADGE[status] ?? 'bg-slate-100 text-slate-700'
                          }`}
                        >
                          {status.replace('_', ' ')}
                        </span>
                      </div>
                      <p className="mt-0.5 text-xs text-slate-500">
                        {doc.original_filename} · {doc.file_type.toUpperCase()} ·{' '}
                        {doc.latest_job
                          ? `${doc.latest_job.imported_rows} imported, ${doc.latest_job.skipped_rows} skipped, ${doc.latest_job.failed_rows} failed (of ${doc.latest_job.total_rows})`
                          : `${doc.processed_records}/${doc.total_records} processed`}
                      </p>
                    </div>
                    {canManageProjects && (
                      <button
                        type="button"
                        disabled={deletingId === doc.id}
                        onClick={() => handleDelete(doc)}
                        className="rounded-lg border border-rose-200 p-1.5 text-rose-600 hover:bg-rose-50 disabled:opacity-50"
                        aria-label={`Delete ${doc.name}`}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                  {errors.length > 0 && (
                    <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                      <p className="font-semibold">Row validation errors:</p>
                      <ul className="mt-1 list-disc space-y-0.5 pl-4">
                        {errors.slice(0, 5).map((err, i) => (
                          <li key={i}>
                            Row {err.row}: {err.error}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </main>
  );
}
