'use client';

import React, { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Building2, History, Plus, ShieldAlert, ShieldCheck, Trash2, UserPlus } from 'lucide-react';
import type { OrgRole } from '@/lib/authApi';
import {
  getAIPolicy,
  updateAIPolicy,
  type AIPolicy,
  type AllowedAIProvider,
} from '@/lib/analyticsApi';
import {
  applyRetentionPolicy,
  deleteOrganization,
  getRetentionPolicy,
  listAuditLogs,
  updateRetentionPolicy,
  type AuditLogEntry,
  type RetentionPolicy,
} from '@/lib/governanceApi';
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
  const [aiPolicy, setAiPolicy] = useState<AIPolicy | null>(null);
  const [retention, setRetention] = useState<RetentionPolicy | null>(null);
  const [retentionDaysInput, setRetentionDaysInput] = useState('');
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);
  const [deleteSlugInput, setDeleteSlugInput] = useState('');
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
    getAIPolicy(activeOrg.organization_id)
      .then((policy) => {
        if (!cancelled) setAiPolicy(policy);
      })
      .catch(() => {
        if (!cancelled) setAiPolicy(null);
      });
    getRetentionPolicy(activeOrg.organization_id)
      .then((rp) => {
        if (!cancelled) {
          setRetention(rp);
          setRetentionDaysInput(
            rp.feedback_retention_days ? String(rp.feedback_retention_days) : ''
          );
        }
      })
      .catch(() => {
        if (!cancelled) setRetention(null);
      });
    if (canManageOrg) {
      listAuditLogs(activeOrg.organization_id, 20)
        .then((logs) => {
          if (!cancelled) setAuditLogs(logs);
        })
        .catch(() => {
          if (!cancelled) setAuditLogs([]);
        });
    }
    return () => {
      cancelled = true;
    };
  }, [activeOrg, canManageOrg]);

  const handleSaveRetention = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!activeOrg || !canManageOrg) return;
    setBusyAction('retention');
    setFeedback(null);
    try {
      const days = retentionDaysInput.trim() ? Number(retentionDaysInput) : null;
      const updated = await updateRetentionPolicy(activeOrg.organization_id, {
        feedback_retention_days: days,
      });
      setRetention(updated);
      setFeedback({ type: 'success', text: 'Retention policy saved.' });
      const logs = await listAuditLogs(activeOrg.organization_id, 20);
      setAuditLogs(logs);
    } catch (err) {
      setFeedback({
        type: 'error',
        text: err instanceof Error ? err.message : 'Unable to save retention policy.',
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handleApplyRetention = async () => {
    if (!activeOrg || activeRole !== 'owner') return;
    setBusyAction('retention-apply');
    setFeedback(null);
    try {
      const res = await applyRetentionPolicy(activeOrg.organization_id);
      setFeedback({
        type: 'success',
        text: `Retention applied: ${res.deleted_feedback_count} expired feedback record(s) removed.`,
      });
      const logs = await listAuditLogs(activeOrg.organization_id, 20);
      setAuditLogs(logs);
    } catch (err) {
      setFeedback({
        type: 'error',
        text: err instanceof Error ? err.message : 'Unable to apply retention policy.',
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handleDeleteOrg = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!activeOrg || activeRole !== 'owner') return;
    setBusyAction('delete-org');
    setFeedback(null);
    try {
      await deleteOrganization(activeOrg.organization_id, deleteSlugInput.trim());
      setDeleteSlugInput('');
      await refreshWorkspace();
      setFeedback({ type: 'success', text: 'Organization permanently deleted.' });
    } catch (err) {
      setFeedback({
        type: 'error',
        text: err instanceof Error ? err.message : 'Unable to delete organization.',
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handlePolicySave = async (
    patch: Partial<
      Pick<
        AIPolicy,
        'allow_external_ai' | 'allowed_providers' | 'redact_pii_before_external' | 'retain_raw_output'
      >
    >
  ) => {
    if (!activeOrg || !canManageOrg || !aiPolicy) return;
    setBusyAction('ai-policy');
    setFeedback(null);
    try {
      const updated = await updateAIPolicy(activeOrg.organization_id, patch);
      setAiPolicy(updated);
      setFeedback({ type: 'success', text: 'AI data-processing policy saved.' });
    } catch (err) {
      setFeedback({
        type: 'error',
        text: err instanceof Error ? err.message : 'Unable to update AI policy.',
      });
    } finally {
      setBusyAction(null);
    }
  };

  const toggleProvider = (provider: AllowedAIProvider) => {
    if (!aiPolicy) return;
    const current = new Set(aiPolicy.allowed_providers);
    if (current.has(provider)) {
      if (current.size === 1) return;
      current.delete(provider);
    } else {
      current.add(provider);
    }
    void handlePolicySave({ allowed_providers: Array.from(current) });
  };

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

      {/* AI Data-Processing Policy */}
      {activeOrg && aiPolicy && (
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="mb-4 flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-indigo-600" />
            <div>
              <h2 className="text-sm font-semibold text-slate-900">AI data-processing policy</h2>
              <p className="text-xs text-slate-500">
                Customer feedback is processed strictly locally unless external AI is explicitly
                enabled below.
              </p>
            </div>
          </div>

          <div className="space-y-4 text-sm">
            <label className="flex items-start justify-between gap-4 rounded-lg border border-slate-200 p-3">
              <div>
                <p className="font-medium text-slate-900">Allow external AI providers</p>
                <p className="text-xs text-slate-500">
                  Off by default. Enables sending feedback text to allowed external LLM APIs when
                  configured.
                </p>
              </div>
              <input
                type="checkbox"
                checked={aiPolicy.allow_external_ai}
                disabled={!canManageOrg || busyAction === 'ai-policy'}
                onChange={(e) => void handlePolicySave({ allow_external_ai: e.target.checked })}
                className="mt-1 h-4 w-4 rounded border-slate-300 text-indigo-600"
              />
            </label>

            <label className="flex items-start justify-between gap-4 rounded-lg border border-slate-200 p-3">
              <div>
                <p className="font-medium text-slate-900">Redact PII before external calls</p>
                <p className="text-xs text-slate-500">
                  Replaces emails, phone numbers, API keys, SSNs, and IPs prior to external
                  processing.
                </p>
              </div>
              <input
                type="checkbox"
                checked={aiPolicy.redact_pii_before_external}
                disabled={!canManageOrg || busyAction === 'ai-policy'}
                onChange={(e) =>
                  void handlePolicySave({ redact_pii_before_external: e.target.checked })
                }
                className="mt-1 h-4 w-4 rounded border-slate-300 text-indigo-600"
              />
            </label>

            <div className="rounded-lg border border-slate-200 p-3">
              <p className="mb-2 font-medium text-slate-900">Allowed AI providers</p>
              <div className="flex flex-wrap gap-4">
                {(['local', 'gemini'] as AllowedAIProvider[]).map((provider) => (
                  <label key={provider} className="inline-flex items-center gap-2 text-xs font-medium text-slate-700">
                    <input
                      type="checkbox"
                      checked={aiPolicy.allowed_providers.includes(provider)}
                      disabled={!canManageOrg || busyAction === 'ai-policy'}
                      onChange={() => toggleProvider(provider)}
                      className="h-4 w-4 rounded border-slate-300 text-indigo-600"
                    />
                    <span className="uppercase">{provider}</span>
                  </label>
                ))}
              </div>
            </div>
          </div>
        </section>
      )}

      {/* Data Retention Policy */}
      {activeOrg && retention && (
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="mb-4 flex items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Data retention policy</h2>
              <p className="text-xs text-slate-500">
                Leave blank to retain feedback indefinitely. Only owners can execute retention
                purges.
              </p>
            </div>
          </div>
          <form onSubmit={handleSaveRetention} className="flex flex-wrap items-end gap-3">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">
                Feedback retention (days)
              </label>
              <input
                type="number"
                min={1}
                max={3650}
                disabled={!canManageOrg}
                value={retentionDaysInput}
                onChange={(e) => setRetentionDaysInput(e.target.value)}
                placeholder="e.g. 365"
                className="w-44 rounded-lg border border-slate-200 px-3 py-2 text-sm disabled:bg-slate-50"
              />
            </div>
            {canManageOrg && (
              <button
                type="submit"
                disabled={busyAction === 'retention'}
                className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
              >
                {busyAction === 'retention' ? 'Saving...' : 'Save policy'}
              </button>
            )}
            {activeRole === 'owner' && retention.feedback_retention_days && (
              <button
                type="button"
                disabled={busyAction === 'retention-apply'}
                onClick={() => void handleApplyRetention()}
                className="rounded-lg border border-amber-300 bg-amber-50 px-4 py-2 text-sm font-semibold text-amber-800 hover:bg-amber-100 disabled:opacity-60"
              >
                Apply purge now
              </button>
            )}
          </form>
        </section>
      )}

      {/* Audit Logs */}
      {activeOrg && canManageOrg && (
        <section className="rounded-xl border border-slate-200 bg-white shadow-xs">
          <div className="flex items-center gap-2 border-b border-slate-100 px-5 py-4">
            <History className="h-4 w-4 text-indigo-600" />
            <h2 className="text-sm font-semibold text-slate-900">Audit logs</h2>
          </div>
          {auditLogs.length === 0 ? (
            <p className="p-6 text-xs text-slate-500">No governance events recorded yet.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-100 bg-slate-50 font-semibold uppercase text-slate-500">
                  <tr>
                    <th className="px-5 py-2.5">Action</th>
                    <th className="px-5 py-2.5">Resource</th>
                    <th className="px-5 py-2.5">Request ID</th>
                    <th className="px-5 py-2.5">Timestamp</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {auditLogs.map((log) => (
                    <tr key={log.id}>
                      <td className="px-5 py-2.5 font-mono text-slate-800">{log.action}</td>
                      <td className="px-5 py-2.5 text-slate-600">{log.resource_type}</td>
                      <td className="px-5 py-2.5 font-mono text-slate-500">
                        {log.request_id || '—'}
                      </td>
                      <td className="px-5 py-2.5 text-slate-500">
                        {new Date(log.created_at).toLocaleString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {/* Danger Zone: Delete Organization */}
      {activeOrg && activeRole === 'owner' && (
        <section className="rounded-xl border border-rose-200 bg-rose-50/40 p-5">
          <div className="mb-3 flex items-center gap-2 text-rose-800">
            <ShieldAlert className="h-4 w-4" />
            <h2 className="text-sm font-semibold">Danger zone — Delete organization</h2>
          </div>
          <p className="mb-3 text-xs text-rose-700">
            Permanently deletes all projects, feedback, documents, analyses, and storage files for{' '}
            <strong>{activeOrg.organization_name}</strong>. Type{' '}
            <code className="rounded bg-rose-100 px-1 py-0.5">{activeOrg.organization_slug}</code>{' '}
            to confirm.
          </p>
          <form onSubmit={handleDeleteOrg} className="flex flex-wrap items-center gap-3">
            <input
              type="text"
              required
              value={deleteSlugInput}
              onChange={(e) => setDeleteSlugInput(e.target.value)}
              placeholder={activeOrg.organization_slug}
              className="rounded-lg border border-rose-200 bg-white px-3 py-2 text-sm"
            />
            <button
              type="submit"
              disabled={
                busyAction === 'delete-org' ||
                deleteSlugInput.trim() !== activeOrg.organization_slug
              }
              className="rounded-lg bg-rose-600 px-4 py-2 text-sm font-semibold text-white hover:bg-rose-700 disabled:opacity-50"
            >
              {busyAction === 'delete-org' ? 'Deleting...' : 'Delete permanently'}
            </button>
          </form>
        </section>
      )}
    </main>
  );
}
