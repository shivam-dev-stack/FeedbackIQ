'use client';

import React, { useState } from 'react';
import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { useQueryClient } from '@tanstack/react-query';
import {
  BarChart3,
  Building2,
  CreditCard,
  FolderKanban,
  LayoutDashboard,
  Lightbulb,
  LogOut,
  Menu,
  MessageSquareText,
  Plus,
  Settings,
  Sparkles,
  UploadCloud,
  X,
} from 'lucide-react';
import { logout } from '@/lib/authApi';
import { ApiError } from '@/lib/api/client';
import { useWorkspace } from './WorkspaceContext';

const navItems = [
  { href: '/dashboard', label: 'Overview', icon: LayoutDashboard, exact: true },
  { href: '/dashboard/insights', label: 'Insights', icon: BarChart3, exact: false },
  { href: '/dashboard/recommendations', label: 'Recommendations', icon: Lightbulb, exact: false },
  { href: '/dashboard/feedback', label: 'Feedback', icon: MessageSquareText, exact: false },
  { href: '/dashboard/imports', label: 'Imports', icon: UploadCloud, exact: false },
  { href: '/dashboard/projects', label: 'Projects', icon: FolderKanban, exact: false },
  { href: '/dashboard/billing', label: 'Billing & Usage', icon: CreditCard, exact: false },
  { href: '/dashboard/settings', label: 'Team & Settings', icon: Settings, exact: false },
];

export default function DashboardSidebar() {
  const pathname = usePathname();
  const router = useRouter();
  const queryClient = useQueryClient();
  const {
    user,
    memberships,
    activeOrg,
    activeRole,
    projects,
    activeProject,
    canManageProjects,
    isProjectsLoading,
    setActiveOrg,
    setActiveProject,
  } = useWorkspace();

  const [mobileOpen, setMobileOpen] = useState(false);
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const [logoutError, setLogoutError] = useState('');

  const handleLogout = async () => {
    setLogoutError('');
    setIsLoggingOut(true);
    try {
      await logout();
      queryClient.clear();
      router.replace('/signin');
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        queryClient.clear();
        router.replace('/signin');
        return;
      }
      setLogoutError(err instanceof Error ? err.message : 'Unable to log out right now.');
    } finally {
      setIsLoggingOut(false);
    }
  };

  const sidebarContent = (
    <div className="flex h-full flex-col border-r border-slate-200 bg-white">
      <div className="flex h-16 items-center justify-between border-b border-slate-200 px-5">
        <Link href="/dashboard" className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 text-white shadow-sm">
            <Sparkles className="h-4 w-4" />
          </div>
          <span className="text-base font-bold tracking-tight text-slate-900">FeedbackIQ</span>
        </Link>
        <button
          type="button"
          onClick={() => setMobileOpen(false)}
          className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 lg:hidden"
          aria-label="Close navigation"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      {/* Organization & Project Switchers */}
      <div className="space-y-4 border-b border-slate-100 p-4">
        <div className="space-y-1.5">
          <label
            htmlFor="org-switcher"
            className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500"
          >
            <Building2 className="h-3.5 w-3.5" />
            Organization
          </label>
          <select
            id="org-switcher"
            value={activeOrg?.organization_id ?? ''}
            onChange={(e) => setActiveOrg(e.target.value)}
            disabled={memberships.length === 0}
            className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm font-medium text-slate-800 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 disabled:opacity-60"
          >
            {memberships.length === 0 && <option value="">No organizations</option>}
            {memberships.map((m) => (
              <option key={m.organization_id} value={m.organization_id}>
                {m.organization_name} ({m.role})
              </option>
            ))}
          </select>
        </div>

        <div className="space-y-1.5">
          <div className="flex items-center justify-between">
            <label
              htmlFor="project-switcher"
              className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500"
            >
              <FolderKanban className="h-3.5 w-3.5" />
              Project
            </label>
            {canManageProjects && (
              <Link
                href="/dashboard/create-projects"
                className="inline-flex items-center gap-0.5 text-[11px] font-semibold text-indigo-600 hover:text-indigo-700"
                onClick={() => setMobileOpen(false)}
              >
                <Plus className="h-3 w-3" /> New
              </Link>
            )}
          </div>
          <select
            id="project-switcher"
            value={activeProject?.id ?? ''}
            onChange={(e) => setActiveProject(e.target.value || null)}
            disabled={isProjectsLoading || projects.length === 0}
            className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm font-medium text-slate-800 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 disabled:opacity-60"
          >
            {isProjectsLoading && <option value="">Loading projects...</option>}
            {!isProjectsLoading && projects.length === 0 && (
              <option value="">No projects yet</option>
            )}
            {projects.map((project) => (
              <option key={project.id} value={project.id}>
                {project.name}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Navigation */}
      <nav className="flex-1 space-y-1 p-3" aria-label="Workspace navigation">
        {navItems.map((item) => {
          const Icon = item.icon;
          const isActive = item.exact
            ? pathname === item.href
            : pathname.startsWith(item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={() => setMobileOpen(false)}
              className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition ${
                isActive
                  ? 'bg-indigo-50 text-indigo-700'
                  : 'text-slate-600 hover:bg-slate-50 hover:text-slate-900'
              }`}
            >
              <Icon className="h-4 w-4 shrink-0" />
              {item.label}
            </Link>
          );
        })}
      </nav>

      {/* User Footer */}
      <div className="border-t border-slate-200 p-4">
        <div className="mb-3 flex items-center justify-between gap-2">
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold text-slate-900">
              {user?.full_name || user?.email || 'Loading...'}
            </p>
            <p className="truncate text-xs text-slate-500">{user?.email || ''}</p>
          </div>
          {activeRole && (
            <span className="shrink-0 rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-slate-600">
              {activeRole}
            </span>
          )}
        </div>
        <button
          type="button"
          onClick={handleLogout}
          disabled={isLoggingOut}
          className="flex w-full items-center justify-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-sm font-medium text-slate-700 transition hover:bg-slate-50 disabled:opacity-60"
        >
          <LogOut className="h-4 w-4" />
          {isLoggingOut ? 'Logging out...' : 'Log out'}
        </button>
        {logoutError && (
          <p className="mt-2 text-xs text-rose-600" role="alert">
            {logoutError}
          </p>
        )}
      </div>
    </div>
  );

  return (
    <>
      {/* Mobile Header Bar */}
      <div className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-slate-200 bg-white px-4 lg:hidden">
        <Link href="/dashboard" className="flex items-center gap-2">
          <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-indigo-600 text-white">
            <Sparkles className="h-3.5 w-3.5" />
          </div>
          <span className="text-sm font-bold text-slate-900">FeedbackIQ</span>
        </Link>
        <button
          type="button"
          onClick={() => setMobileOpen(true)}
          className="rounded-lg p-2 text-slate-600 hover:bg-slate-100"
          aria-label="Open navigation"
        >
          <Menu className="h-5 w-5" />
        </button>
      </div>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-900/40 backdrop-blur-xs"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-50 w-72 max-w-[85vw]">{sidebarContent}</aside>
        </div>
      )}

      {/* Desktop Sidebar */}
      <aside className="hidden lg:fixed lg:inset-y-0 lg:left-0 lg:block lg:w-64">
        {sidebarContent}
      </aside>
    </>
  );
}
