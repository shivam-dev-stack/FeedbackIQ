import { apiFetch } from "./api/client";

export interface Project {
  id: string;
  organization_id: string;
  name: string;
  description: string | null;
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
