import { apiFetch } from "./api/client";

export interface AuditLogEntry {
  id: string;
  organization_id: string;
  actor_user_id: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  metadata: Record<string, unknown>;
  ip_address: string | null;
  request_id: string | null;
  created_at: string;
}

export interface RetentionPolicy {
  organization_id: string;
  feedback_retention_days: number | null;
  delete_raw_files_after_import: boolean;
  updated_at: string | null;
}

export interface RetentionApplyResult {
  organization_id: string;
  retention_days: number | null;
  deleted_feedback_count: number;
}

export async function listAuditLogs(
  orgId: string,
  limit = 25
): Promise<AuditLogEntry[]> {
  return apiFetch<AuditLogEntry[]>(
    `/organizations/${encodeURIComponent(orgId)}/audit-logs?limit=${limit}`,
    { method: "GET" }
  );
}

export async function getRetentionPolicy(orgId: string): Promise<RetentionPolicy> {
  return apiFetch<RetentionPolicy>(
    `/organizations/${encodeURIComponent(orgId)}/retention-policy`,
    { method: "GET" }
  );
}

export async function updateRetentionPolicy(
  orgId: string,
  data: {
    feedback_retention_days?: number | null;
    delete_raw_files_after_import?: boolean;
  }
): Promise<RetentionPolicy> {
  return apiFetch<RetentionPolicy>(
    `/organizations/${encodeURIComponent(orgId)}/retention-policy`,
    { method: "PATCH", body: JSON.stringify(data) }
  );
}

export async function applyRetentionPolicy(orgId: string): Promise<RetentionApplyResult> {
  return apiFetch<RetentionApplyResult>(
    `/organizations/${encodeURIComponent(orgId)}/retention-policy/apply`,
    { method: "POST" }
  );
}

export async function deleteOrganization(
  orgId: string,
  confirmSlug: string
): Promise<{ success: boolean; message: string }> {
  return apiFetch<{ success: boolean; message: string }>(
    `/organizations/${encodeURIComponent(orgId)}`,
    { method: "DELETE", body: JSON.stringify({ confirm_slug: confirmSlug }) }
  );
}
