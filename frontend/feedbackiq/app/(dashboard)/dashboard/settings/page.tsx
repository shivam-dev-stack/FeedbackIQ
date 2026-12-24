'use client';

import React, { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Building2, Plus, Trash2, UserPlus } from 'lucide-react';
import type { OrgRole } from '@/lib/authApi';
import {
  addOrganizationMember,
  createOrganization,
  listOrganizationMembers,
  removeOrganizationMember,
  updateOrganization,
  updateOrganizationMemberRole,
  type OrganizationMember,
} from '@/lib/organizationApi';
import { useWorkspace } from '@/components/dashboard/WorkspaceContext';

const ALL_ASSIGNABLE: OrgRole[] = ['admin', 'analyst', 'viewer'];
const ADMIN_ASSIGNABLE: OrgRole[] = ['analyst', 'viewer'];

export default function SettingsPage() {
  const {
    user,
    activeOrg,
    activeRole,
    isLoading,
    canManageOrg,
    canManageMembers,
    refreshWorkspace,
  } = useWorkspace();

  const [orgNameDraft, setOrgNameDraft] = useState<{ orgId: string; value: string } | null>(null);
  const [newOrgName, setNewOrgName] = useState('');
  const [members, setMembers] = useState<OrganizationMember[]>([]);
  const [membersLoading, setMembersLoading] = useState(false);
  const [memberEmail, setMemberEmail] = useState('');
  const [memberRole, setMemberRole] = useState<OrgRole>('viewer');
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ type: 'error' | 'success'; text: string } | null>(
    null
  );

  const orgName =
    activeOrg && orgNameDraft?.orgId === activeOrg.organization_id
      ? orgNameDraft.value
      : (activeOrg?.organization_name ?? '');

  const loadMembers = useCallback(async (orgId: string) => {
    setMembersLoading(true);
    try {
      const items = await listOrganizationMembers(orgId);
      setMembers(items);
    } catch (err) {
      setFeedback({
        type: 'error',
        text: err instanceof Error ? err.message : 'Unable to load organization members.',
      });
    } finally {
      setMembersLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!activeOrg) return;
    let cancelled = false;
    listOrganizationMembers(activeOrg.organization_id)
      .then((items) => {
        if (!cancelled) setMembers(items);
      })
      .catch((err) => {
        if (!cancelled) {
          setFeedback({
            type: 'error',
            text: err instanceof Error ? err.message : 'Unable to load organization members.',
          });
        }
      });
    return () => {
      cancelled = true;
    };
  }, [activeOrg]);

  const assignableRoles = activeRole === 'owner' ? ALL_ASSIGNABLE : ADMIN_ASSIGNABLE;

  const handleRenameOrg = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!activeOrg || !canManageOrg || !orgName.trim()) return;
    setBusyAction('rename');
    setFeedback(null);
    try {
      await updateOrganization(activeOrg.organization_id, { name: orgName.trim() });
      await refreshWorkspace(activeOrg.organization_id);
      setFeedback({ type: 'success', text: 'Organization name updated.' });
    } catch (err) {
      setFeedback({
        type: 'error',
        text: err instanceof Error ? err.message : 'Unable to update organization.',
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handleCreateOrg = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!newOrgName.trim()) return;
    setBusyAction('create-org');
    setFeedback(null);
    try {
      const created = await createOrganization({ name: newOrgName.trim() });
      setNewOrgName('');
      await refreshWorkspace(created.id);
      setFeedback({ type: 'success', text: `Switched to new organization "${created.name}".` });
    } catch (err) {
      setFeedback({
        type: 'error',
        text: err instanceof Error ? err.message : 'Unable to create organization.',
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handleAddMember = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!activeOrg || !canManageMembers || !memberEmail.trim()) return;
    setBusyAction('add-member');
    setFeedback(null);
    try {
      await addOrganizationMember(activeOrg.organization_id, {
        email: memberEmail.trim(),
        role: memberRole,
      });
      setMemberEmail('');
      await loadMembers(activeOrg.organization_id);
      setFeedback({ type: 'success', text: 'Member added to organization.' });
    } catch (err) {
      setFeedback({
        type: 'error',
        text: err instanceof Error ? err.message : 'Unable to add member.',
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handleRoleChange = async (member: OrganizationMember, role: OrgRole) => {
    if (!activeOrg) return;
    setBusyAction(`role-${member.id}`);
    setFeedback(null);
    try {
      await updateOrganizationMemberRole(activeOrg.organization_id, member.id, role);
      await loadMembers(activeOrg.organization_id);
      setFeedback({ type: 'success', text: 'Member role updated.' });
    } catch (err) {
      setFeedback({
        type: 'error',
        text: err instanceof Error ? err.message : 'Unable to update member role.',
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handleRemoveMember = async (member: OrganizationMember) => {
    if (!activeOrg) return;
    const isSelf = member.user_id === user?.app_user_id;
    setBusyAction(`remove-${member.id}`);
    setFeedback(null);
    try {
      await removeOrganizationMember(activeOrg.organization_id, member.id);
      if (isSelf) {
        await refreshWorkspace();
      } else {
        await loadMembers(activeOrg.organization_id);
      }
      setFeedback({
        type: 'success',
        text: isSelf ? 'You left the organization.' : 'Member removed.',
      });
    } catch (err) {
      setFeedback({
        type: 'error',
        text: err instanceof Error ? err.message : 'Unable to remove member.',
      });
    } finally {
      setBusyAction(null);
    }
  };

  if (isLoading) {
    return (
      <main className="mx-auto max-w-5xl px-5 py-8 sm:px-8">
        <div className="h-8 w-56 animate-pulse rounded-lg bg-slate-200" />
        <div className="mt-6 h-40 animate-pulse rounded-xl bg-slate-200" />
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-5xl space-y-6 px-5 py-8 sm:px-8">
      <header>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Team &amp; Settings</h1>
        <p className="mt-1 text-sm text-slate-500">
          Manage your active organization, memberships, and role-based access control.
        </p>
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

      <div className="grid gap-6 lg:grid-cols-2">
        {/* Active Organization Settings */}
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="mb-4 flex items-center gap-2">
            <Building2 className="h-4 w-4 text-indigo-600" />
            <h2 className="text-sm font-semibold text-slate-900">Active organization</h2>
          </div>
          {activeOrg ? (
            <form onSubmit={handleRenameOrg} className="space-y-3">
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-600">
                  Organization name
                </label>
                <input
                  type="text"
                  value={orgName}
                  maxLength={150}
                  disabled={!canManageOrg}
                  onChange={(e) =>
                    activeOrg &&
                    setOrgNameDraft({ orgId: activeOrg.organization_id, value: e.target.value })
                  }
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm disabled:bg-slate-50 disabled:text-slate-500"
                />
              </div>
              <p className="text-xs text-slate-500">
                Slug: <code className="rounded bg-slate-100 px-1.5 py-0.5">{activeOrg.organization_slug}</code>
              </p>
              {canManageOrg && (
                <button
                  type="submit"
                  disabled={busyAction === 'rename'}
                  className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
                >
                  {busyAction === 'rename' ? 'Saving...' : 'Save changes'}
                </button>
              )}
            </form>
          ) : (
            <p className="text-sm text-slate-500">No active organization selected.</p>
          )}
        </section>

        {/* Create New Organization */}
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="mb-4 flex items-center gap-2">
            <Plus className="h-4 w-4 text-indigo-600" />
            <h2 className="text-sm font-semibold text-slate-900">Create new organization</h2>
          </div>
          <form onSubmit={handleCreateOrg} className="space-y-3">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">
                Organization name
              </label>
              <input
                type="text"
                required
                maxLength={150}
                value={newOrgName}
                onChange={(e) => setNewOrgName(e.target.value)}
                placeholder="e.g. Acme Analytics"
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              />
            </div>
            <p className="text-xs text-slate-500">
              You will be assigned the <strong>owner</strong> role on the new organization.
            </p>
            <button
              type="submit"
              disabled={busyAction === 'create-org'}
              className="rounded-lg border border-slate-200 bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-60"
            >
              {busyAction === 'create-org' ? 'Creating...' : 'Create organization'}
            </button>
          </form>
        </section>
      </div>

      {/* Memberships */}
      <section className="rounded-xl border border-slate-200 bg-white shadow-xs">
        <div className="border-b border-slate-100 px-5 py-4">
          <h2 className="text-sm font-semibold text-slate-900">Organization members</h2>
          <p className="mt-0.5 text-xs text-slate-500">
            Owners manage admins, analysts, and viewers. Admins manage analysts and viewers.
          </p>
        </div>

        {canManageMembers && activeOrg && (
          <form
            onSubmit={handleAddMember}
            className="grid gap-3 border-b border-slate-100 bg-slate-50/70 px-5 py-4 sm:grid-cols-12"
          >
            <div className="sm:col-span-7">
              <label className="mb-1 block text-xs font-semibold text-slate-600">
                Existing user email
              </label>
              <input
                type="email"
                required
                value={memberEmail}
                onChange={(e) => setMemberEmail(e.target.value)}
                placeholder="colleague@company.com"
                className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm"
              />
            </div>
            <div className="sm:col-span-3">
              <label className="mb-1 block text-xs font-semibold text-slate-600">Role</label>
              <select
                value={memberRole}
                onChange={(e) => setMemberRole(e.target.value as OrgRole)}
                className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm"
              >
                {assignableRoles.map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex items-end sm:col-span-2">
              <button
                type="submit"
                disabled={busyAction === 'add-member'}
                className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
              >
                <UserPlus className="h-4 w-4" /> Add
              </button>
            </div>
          </form>
        )}

        {membersLoading ? (
          <div className="p-8 text-center text-sm text-slate-500">Loading members...</div>
        ) : members.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500">No members found.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-100 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3">Member</th>
                  <th className="px-5 py-3">Email</th>
                  <th className="px-5 py-3">Role</th>
                  <th className="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {members.map((member) => {
                  const isSelf = member.user_id === user?.app_user_id;
                  const canEditTarget =
                    member.role !== 'owner' &&
                    (activeRole === 'owner' ||
                      (activeRole === 'admin' &&
                        (member.role === 'analyst' || member.role === 'viewer')));
                  const canRemoveTarget = member.role !== 'owner' && (canEditTarget || isSelf);

                  return (
                    <tr key={member.id}>
                      <td className="px-5 py-3 font-medium text-slate-900">
                        {member.full_name || 'Unnamed user'}
                        {isSelf && (
                          <span className="ml-2 rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-slate-500">
                            You
                          </span>
                        )}
                      </td>
                      <td className="px-5 py-3 text-slate-600">{member.email || '—'}</td>
                      <td className="px-5 py-3">
                        {canEditTarget ? (
                          <select
                            aria-label={`Role for ${member.email || member.full_name}`}
                            value={member.role}
                            disabled={busyAction === `role-${member.id}`}
                            onChange={(e) =>
                              handleRoleChange(member, e.target.value as OrgRole)
                            }
                            className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium"
                          >
                            {assignableRoles.map((r) => (
                              <option key={r} value={r}>
                                {r}
                              </option>
                            ))}
                          </select>
                        ) : (
                          <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold uppercase text-slate-600">
                            {member.role}
                          </span>
                        )}
                      </td>
                      <td className="px-5 py-3 text-right">
                        {canRemoveTarget && (
                          <button
                            type="button"
                            disabled={busyAction === `remove-${member.id}`}
                            onClick={() => handleRemoveMember(member)}
                            className="inline-flex items-center gap-1 rounded-lg border border-rose-200 px-2.5 py-1 text-xs font-semibold text-rose-600 hover:bg-rose-50 disabled:opacity-50"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                            {isSelf ? 'Leave' : 'Remove'}
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </main>
  );
}
