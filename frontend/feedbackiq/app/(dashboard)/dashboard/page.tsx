'use client';

import Link from 'next/link';
import { Building2, FolderKanban, Plus, Settings } from 'lucide-react';
import { useWorkspace } from '@/components/dashboard/WorkspaceContext';

export default function Dashboard() {
  const {
    user,
    memberships,
    activeOrg,
    activeRole,
    projects,
    activeProject,
    isLoading,
    error,
    canManageProjects,
  } = useWorkspace();

  if (isLoading) {
    return (
      <main className="mx-auto max-w-6xl space-y-6 px-5 py-8 sm:px-8">
        <div className="h-9 w-64 animate-pulse rounded-lg bg-slate-200" />
        <div className="grid gap-4 sm:grid-cols-3">
          <div className="h-28 animate-pulse rounded-xl bg-slate-200" />
          <div className="h-28 animate-pulse rounded-xl bg-slate-200" />
          <div className="h-28 animate-pulse rounded-xl bg-slate-200" />
        </div>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-5 py-8 sm:px-8">
      <header className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
            {activeOrg ? activeOrg.organization_name : 'Workspace'}
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
            Welcome{user?.full_name ? `, ${user.full_name}` : ''}
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Manage your organizations, projects, and team roles from one workspace.
          </p>
        </div>
        {canManageProjects && (
          <Link
            href="/dashboard/projects"
            className="inline-flex items-center gap-2 self-start rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white shadow-xs transition hover:bg-indigo-700 sm:self-auto"
          >
            <Plus className="h-4 w-4" />
            New project
          </Link>
        )}
      </header>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
        >
          {error}
        </div>
      )}

      <section aria-label="Workspace summary" className="grid gap-4 sm:grid-cols-3">
        <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between text-slate-500">
            <span className="text-xs font-semibold uppercase tracking-wide">Organizations</span>
            <Building2 className="h-4 w-4" />
          </div>
          <p className="mt-3 text-3xl font-bold tracking-tight text-slate-900">
            {memberships.length}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Active role:{' '}
            <span className="font-semibold uppercase text-slate-700">{activeRole ?? '—'}</span>
          </p>
        </article>

        <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between text-slate-500">
            <span className="text-xs font-semibold uppercase tracking-wide">
              Projects in active org
            </span>
            <FolderKanban className="h-4 w-4" />
          </div>
          <p className="mt-3 text-3xl font-bold tracking-tight text-slate-900">
            {projects.length}
          </p>
          <p className="mt-1 truncate text-xs text-slate-500">
            Active project:{' '}
            <span className="font-semibold text-slate-700">
              {activeProject ? activeProject.name : 'None selected'}
            </span>
          </p>
        </article>

        <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-center justify-between text-slate-500">
            <span className="text-xs font-semibold uppercase tracking-wide">Feedback records</span>
            <Settings className="h-4 w-4" />
          </div>
          <p className="mt-3 text-3xl font-bold tracking-tight text-slate-400">—</p>
          <p className="mt-1 text-xs text-slate-500">
            Ingestion &amp; analytics arrive in Phases 2–4.
          </p>
        </article>
      </section>

      <section className="grid gap-6 lg:grid-cols-2">
        <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Projects</h2>
            <Link
              href="/dashboard/projects"
              className="text-xs font-semibold text-indigo-600 hover:text-indigo-700"
            >
              Manage all →
            </Link>
          </div>
          {projects.length === 0 ? (
            <div className="rounded-lg border border-dashed border-slate-200 p-6 text-center">
              <p className="text-sm font-medium text-slate-700">No projects in this organization</p>
              <p className="mt-1 text-xs text-slate-500">
                {canManageProjects
                  ? 'Create a project to organize customer feedback streams.'
                  : 'Ask an owner or admin to create a project.'}
              </p>
            </div>
          ) : (
            <ul className="divide-y divide-slate-100">
              {projects.slice(0, 5).map((project) => (
                <li key={project.id} className="py-2.5">
                  <p className="text-sm font-medium text-slate-900">{project.name}</p>
                  <p className="truncate text-xs text-slate-500">
                    {project.description || 'No description'}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </article>

        <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Organizations</h2>
            <Link
              href="/dashboard/settings"
              className="text-xs font-semibold text-indigo-600 hover:text-indigo-700"
            >
              Team &amp; settings →
            </Link>
          </div>
          {memberships.length === 0 ? (
            <p className="text-sm text-slate-500">You are not a member of any organization.</p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {memberships.map((m) => (
                <li key={m.organization_id} className="flex items-center justify-between py-2.5">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-slate-900">
                      {m.organization_name}
                    </p>
                    <p className="truncate text-xs text-slate-500">{m.organization_slug}</p>
                  </div>
                  <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-semibold uppercase text-slate-600">
                    {m.role}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </article>
      </section>
    </main>
  );
}
