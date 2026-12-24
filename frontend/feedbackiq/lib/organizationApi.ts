import { apiFetch } from "./api/client";
import type { OrgRole } from "./authApi";

export interface Organization {
  id: string;
  name: string;
  slug: string;
  role: OrgRole;
  created_at: string;
  updated_at: string;
}

export interface OrganizationMember {
  id: string;
  organization_id: string;
  user_id: string;
  full_name: string | null;
  email: string | null;
  role: OrgRole;
  created_at: string;
}

export async function listOrganizations(): Promise<Organization[]> {
  return apiFetch<Organization[]>("/organizations/", { method: "GET" });
}

export async function createOrganization(data: { name: string }): Promise<Organization> {
  return apiFetch<Organization>("/organizations/", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

export async function updateOrganization(
  orgId: string,
  data: { name: string }
): Promise<Organization> {
  return apiFetch<Organization>(`/organizations/${encodeURIComponent(orgId)}`, {
    method: "PATCH",
    body: JSON.stringify(data),
  });
}

export async function listOrganizationMembers(
  orgId: string
): Promise<OrganizationMember[]> {
  return apiFetch<OrganizationMember[]>(
    `/organizations/${encodeURIComponent(orgId)}/members`,
    { method: "GET" }
  );
}

export async function addOrganizationMember(
  orgId: string,
  data: { email: string; role: OrgRole }
): Promise<OrganizationMember> {
  return apiFetch<OrganizationMember>(
    `/organizations/${encodeURIComponent(orgId)}/members`,
    {
      method: "POST",
      body: JSON.stringify(data),
    }
  );
}

export async function updateOrganizationMemberRole(
  orgId: string,
  memberId: string,
  role: OrgRole
): Promise<OrganizationMember> {
  return apiFetch<OrganizationMember>(
    `/organizations/${encodeURIComponent(orgId)}/members/${encodeURIComponent(memberId)}`,
    {
      method: "PATCH",
      body: JSON.stringify({ role }),
    }
  );
}

export async function removeOrganizationMember(
  orgId: string,
  memberId: string
): Promise<{ success: boolean; message: string }> {
  return apiFetch<{ success: boolean; message: string }>(
    `/organizations/${encodeURIComponent(orgId)}/members/${encodeURIComponent(memberId)}`,
    { method: "DELETE" }
  );
}
