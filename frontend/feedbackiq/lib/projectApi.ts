import { apiFetch } from "./api/client";

export interface Project {
  id: string;
  organization_id: string;
  name: string;
  description: string | null;
}

export async function listProjects(organizationId?: string): Promise<Project[]> {
  return apiFetch<Project[]>("/projects/", {
    method: "GET",
    organizationId,
  });
}

export async function getProject(
  projectId: string,
  organizationId?: string
): Promise<Project> {
  return apiFetch<Project>(`/projects/${encodeURIComponent(projectId)}`, {
    method: "GET",
    organizationId,
  });
}

export async function createProject(
  data: {
    name: string;
    description: string | null;
  },
  organizationId?: string
): Promise<Project> {
  return apiFetch<Project>("/projects/", {
    method: "POST",
    body: JSON.stringify(data),
    organizationId,
  });
}

export async function updateProject(
  projectId: string,
  data: {
    name?: string;
    description?: string | null;
  },
  organizationId?: string
): Promise<Project> {
  return apiFetch<Project>(`/projects/${encodeURIComponent(projectId)}`, {
    method: "PATCH",
    body: JSON.stringify(data),
    organizationId,
  });
}

export async function deleteProject(
  projectId: string,
  organizationId?: string
): Promise<{ success: boolean; message: string }> {
  return apiFetch<{ success: boolean; message: string }>(
    `/projects/${encodeURIComponent(projectId)}`,
    {
      method: "DELETE",
      organizationId,
    }
  );
}
