'use client';

import React, { useMemo, useState, type FormEvent } from 'react';
import Link from 'next/link';
import { Check, FolderKanban, Pencil, Plus, Search, Trash2, X } from 'lucide-react';
import { createProject, deleteProject, updateProject, type Project } from '@/lib/projectApi';
import { useWorkspace } from '@/components/dashboard/WorkspaceContext';

export default function ProjectsPage() {
  const {
    activeOrg,
    projects,
    activeProject,
    isLoading,
    isProjectsLoading,
    canManageProjects,
    setActiveProject,
    refreshProjects,
  } = useWorkspace();

  const [query, setQuery] = useState('');
  const [newName, setNewName] = useState('');
  const [newDescription, setNewDescription] = useState('');
  const [isCreating, setIsCreating] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editName, setEditName] = useState('');
  const [editDescription, setEditDescription] = useState('');
  const [isSaving, setIsSaving] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ type: 'error' | 'success'; text: string } | null>(
    null
  );

  const filteredProjects = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return projects;
    return projects.filter(
      (p) =>
        p.name.toLowerCase().includes(q) ||
        (p.description ?? '').toLowerCase().includes(q)
    );
  }, [projects, query]);

  const handleCreate = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!activeOrg || !canManageProjects) return;
    const trimmed = newName.trim();
    if (!trimmed) return;

    setFeedback(null);
    setIsCreating(true);
    try {
      const created = await createProject(
        { name: trimmed, description: newDescription.trim() || null },
        activeOrg.organization_id
      );
      setNewName('');
      setNewDescription('');
      await refreshProjects(activeOrg.organization_id);
      setActiveProject(created.id);
      setFeedback({ type: 'success', text: `Project "${created.name}" created.` });
    } catch (err) {
      setFeedback({
        type: 'error',
        text: err instanceof Error ? err.message : 'Unable to create project.',
      });
    } finally {
      setIsCreating(false);
    }
  };

  const startEdit = (project: Project) => {
    setEditingId(project.id);
    setEditName(project.name);
    setEditDescription(project.description ?? '');
    setFeedback(null);
  };

  const handleSaveEdit = async (projectId: string) => {
    if (!activeOrg || !canManageProjects) return;
    const trimmed = editName.trim();
    if (!trimmed) {
      setFeedback({ type: 'error', text: 'Project name cannot be empty.' });
      return;
    }

    setIsSaving(true);
    setFeedback(null);
    try {
      await updateProject(
        projectId,
        { name: trimmed, description: editDescription.trim() || null },
        activeOrg.organization_id
      );
      setEditingId(null);
      await refreshProjects(activeOrg.organization_id);
      setFeedback({ type: 'success', text: 'Project updated.' });
    } catch (err) {
      setFeedback({
        type: 'error',
        text: err instanceof Error ? err.message : 'Unable to update project.',
      });
    } finally {
      setIsSaving(false);
    }
  };

  const handleDelete = async (project: Project) => {
    if (!activeOrg || !canManageProjects) return;
    setDeletingId(project.id);
    setFeedback(null);
    try {
      await deleteProject(project.id, activeOrg.organization_id);
      await refreshProjects(activeOrg.organization_id);
      setFeedback({ type: 'success', text: `Project "${project.name}" deleted.` });
    } catch (err) {
      setFeedback({
        type: 'error',
        text: err instanceof Error ? err.message : 'Unable to delete project.',
      });
    } finally {
      setDeletingId(null);
    }
  };

  if (isLoading) {
    return (
      <main className="mx-auto max-w-6xl px-5 py-8 sm:px-8">
        <div className="h-8 w-48 animate-pulse rounded-lg bg-slate-200" />
        <div className="mt-6 h-48 animate-pulse rounded-xl bg-slate-200" />
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-5 py-8 sm:px-8">
      <header className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Projects</h1>
          <p className="mt-1 text-sm text-slate-500">
            {activeOrg
              ? `Manage projects in ${activeOrg.organization_name}.`
              : 'Select an organization to view projects.'}
          </p>
        </div>
        {canManageProjects && (
          <Link
            href="/dashboard/create-projects"
            className="inline-flex items-center gap-2 self-start rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-700 shadow-xs transition hover:bg-slate-50 sm:self-auto"
          >
            Guided setup
          </Link>
        )}
      </header>

      {feedback && (
        <div
          role={feedback.type === 'error' ? 'alert' : 'status'}
          className={`rounded-lg border px-4 py-3 text-sm ${
            feedback.type === 'error'
              ? 'border-rose-200 bg-rose-50 text-rose-800'
              : 'border-emerald-200 bg-emerald-50 text-emerald-800'
          }`}
        >
          {feedback.text}
        </div>
      )}

      {canManageProjects && activeOrg && (
        <form
          onSubmit={handleCreate}
          className="grid gap-3 rounded-xl border border-slate-200 bg-white p-5 shadow-xs sm:grid-cols-12"
        >
          <div className="sm:col-span-4">
            <label className="mb-1 block text-xs font-semibold text-slate-600">
              New project name
            </label>
            <input
              type="text"
              required
              maxLength={150}
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="e.g. Mobile App iOS"
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
          </div>
          <div className="sm:col-span-6">
            <label className="mb-1 block text-xs font-semibold text-slate-600">
              Description (optional)
            </label>
            <input
              type="text"
              maxLength={2000}
              value={newDescription}
              onChange={(e) => setNewDescription(e.target.value)}
              placeholder="Short summary of the product or feedback channel"
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
          </div>
          <div className="flex items-end sm:col-span-2">
            <button
              type="submit"
              disabled={isCreating}
              className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-indigo-700 disabled:opacity-60"
            >
              <Plus className="h-4 w-4" />
              {isCreating ? 'Adding...' : 'Create'}
            </button>
          </div>
        </form>
      )}

      {!canManageProjects && activeOrg && (
        <div className="rounded-lg border border-slate-200 bg-slate-100 px-4 py-3 text-xs text-slate-600">
          Your role (<strong>{activeOrg.role}</strong>) has read-only access to project settings.
          Contact an organization owner or admin to create, rename, or delete projects.
        </div>
      )}

      <div className="rounded-xl border border-slate-200 bg-white shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-3.5">
          <p className="text-sm font-semibold text-slate-900">
            {projects.length} {projects.length === 1 ? 'project' : 'projects'}
          </p>
          <div className="relative w-full sm:w-64">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search projects..."
              className="w-full rounded-lg border border-slate-200 py-1.5 pl-9 pr-3 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
          </div>
        </div>

        {isProjectsLoading ? (
          <div className="p-8 text-center text-sm text-slate-500">Loading projects...</div>
        ) : filteredProjects.length === 0 ? (
          <div className="flex flex-col items-center justify-center p-12 text-center">
            <FolderKanban className="h-8 w-8 text-slate-300" />
            <p className="mt-3 text-sm font-semibold text-slate-700">
              {projects.length === 0 ? 'No projects yet' : 'No matching projects'}
            </p>
            <p className="mt-1 text-xs text-slate-500">
              {projects.length === 0 && canManageProjects
                ? 'Create your first project above to start organizing customer feedback.'
                : 'Try adjusting your search query.'}
            </p>
          </div>
        ) : (
          <ul className="divide-y divide-slate-100">
            {filteredProjects.map((project) => {
              const isSelected = activeProject?.id === project.id;
              const isEditing = editingId === project.id;
              return (
                <li key={project.id} className="px-5 py-4">
                  {isEditing ? (
                    <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
                      <input
                        type="text"
                        value={editName}
                        maxLength={150}
                        onChange={(e) => setEditName(e.target.value)}
                        className="rounded-lg border border-slate-200 px-3 py-1.5 text-sm sm:w-56"
                      />
                      <input
                        type="text"
                        value={editDescription}
                        maxLength={2000}
                        onChange={(e) => setEditDescription(e.target.value)}
                        placeholder="Description"
                        className="flex-1 rounded-lg border border-slate-200 px-3 py-1.5 text-sm"
                      />
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          disabled={isSaving}
                          onClick={() => handleSaveEdit(project.id)}
                          className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
                        >
                          <Check className="h-3.5 w-3.5" /> Save
                        </button>
                        <button
                          type="button"
                          onClick={() => setEditingId(null)}
                          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-600 hover:bg-slate-50"
                        >
                          <X className="h-3.5 w-3.5" /> Cancel
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <h2 className="truncate text-sm font-semibold text-slate-900">
                            {project.name}
                          </h2>
                          {isSelected && (
                            <span className="rounded-full bg-indigo-50 px-2 py-0.5 text-[11px] font-semibold text-indigo-700">
                              Active
                            </span>
                          )}
                        </div>
                        <p className="mt-0.5 truncate text-xs text-slate-500">
                          {project.description || 'No description'}
                        </p>
                      </div>

                      <div className="flex items-center gap-2">
                        {!isSelected && (
                          <button
                            type="button"
                            onClick={() => setActiveProject(project.id)}
                            className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                          >
                            Switch
                          </button>
                        )}
                        {canManageProjects && (
                          <>
                            <button
                              type="button"
                              onClick={() => startEdit(project)}
                              className="rounded-lg border border-slate-200 p-1.5 text-slate-600 hover:bg-slate-50"
                              aria-label={`Edit ${project.name}`}
                            >
                              <Pencil className="h-3.5 w-3.5" />
                            </button>
                            <button
                              type="button"
                              disabled={deletingId === project.id}
                              onClick={() => handleDelete(project)}
                              className="rounded-lg border border-rose-200 p-1.5 text-rose-600 hover:bg-rose-50 disabled:opacity-50"
                              aria-label={`Delete ${project.name}`}
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          </>
                        )}
                      </div>
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </main>
  );
}
