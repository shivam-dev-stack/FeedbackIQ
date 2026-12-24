import { apiFetch } from "./api/client";

export type FeedbackSourceType = "document" | "manual" | "api";

export interface FeedbackItem {
  id: string;
  organization_id: string;
  project_id: string;
  document_id: string | null;
  source_type: FeedbackSourceType;
  row_number: number | null;
  external_id: string | null;
  feedback_text: string;
  customer_id: string | null;
  customer_name: string | null;
  rating: number | null;
  feedback_date: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface PaginatedFeedback {
  items: FeedbackItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface ImportJob {
  id: string;
  document_id: string;
  status: string;
  total_rows: number;
  imported_rows: number;
  skipped_rows: number;
  failed_rows: number;
  error_details: Array<{ row: number; error: string }>;
  attempts: number;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface DocumentItem {
  id: string;
  project_id: string;
  name: string;
  original_filename: string;
  file_type: string;
  file_size_bytes: number | null;
  checksum: string | null;
  total_records: number;
  processed_records: number;
  failed_records: number;
  status: string;
  created_at: string;
  updated_at: string;
  latest_job: ImportJob | null;
}

export interface DocumentUploadResponse {
  document: DocumentItem;
  job: ImportJob;
  duplicate_file: boolean;
}

export async function listFeedback(
  projectId: string,
  organizationId: string,
  params: {
    page?: number;
    pageSize?: number;
    search?: string;
    sourceType?: FeedbackSourceType | "";
  } = {}
): Promise<PaginatedFeedback> {
  const qs = new URLSearchParams();
  qs.set("page", String(params.page ?? 1));
  qs.set("page_size", String(params.pageSize ?? 25));
  if (params.search?.trim()) qs.set("search", params.search.trim());
  if (params.sourceType) qs.set("source_type", params.sourceType);
  return apiFetch<PaginatedFeedback>(
    `/projects/${encodeURIComponent(projectId)}/feedback?${qs.toString()}`,
    { method: "GET", organizationId }
  );
}

export async function submitManualFeedback(
  projectId: string,
  organizationId: string,
  data: {
    feedback_text: string;
    customer_name?: string | null;
    external_id?: string | null;
    rating?: number | null;
  }
): Promise<{ record: FeedbackItem; duplicate: boolean }> {
  return apiFetch<{ record: FeedbackItem; duplicate: boolean }>(
    `/projects/${encodeURIComponent(projectId)}/feedback`,
    {
      method: "POST",
      body: JSON.stringify(data),
      organizationId,
    }
  );
}

export async function deleteFeedback(
  projectId: string,
  feedbackId: string,
  organizationId: string
): Promise<{ success: boolean; message: string }> {
  return apiFetch<{ success: boolean; message: string }>(
    `/projects/${encodeURIComponent(projectId)}/feedback/${encodeURIComponent(feedbackId)}`,
    { method: "DELETE", organizationId }
  );
}

export async function uploadDocument(
  projectId: string,
  organizationId: string,
  file: File,
  name?: string
): Promise<DocumentUploadResponse> {
  const form = new FormData();
  form.append("file", file);
  if (name?.trim()) form.append("name", name.trim());
  return apiFetch<DocumentUploadResponse>(
    `/projects/${encodeURIComponent(projectId)}/documents`,
    {
      method: "POST",
      body: form,
      organizationId,
    }
  );
}

export async function listDocuments(
  projectId: string,
  organizationId: string
): Promise<DocumentItem[]> {
  return apiFetch<DocumentItem[]>(
    `/projects/${encodeURIComponent(projectId)}/documents`,
    { method: "GET", organizationId }
  );
}

export async function deleteDocument(
  projectId: string,
  documentId: string,
  organizationId: string
): Promise<{ success: boolean; message: string }> {
  return apiFetch<{ success: boolean; message: string }>(
    `/projects/${encodeURIComponent(projectId)}/documents/${encodeURIComponent(documentId)}`,
    { method: "DELETE", organizationId }
  );
}

export async function getImportJob(
  projectId: string,
  jobId: string,
  organizationId: string
): Promise<ImportJob> {
  return apiFetch<ImportJob>(
    `/projects/${encodeURIComponent(projectId)}/import-jobs/${encodeURIComponent(jobId)}`,
    { method: "GET", organizationId }
  );
}
