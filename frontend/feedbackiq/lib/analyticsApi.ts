import { apiFetch } from "./api/client";

export type AllowedAIProvider = "local" | "gemini";
export type RecommendationStatus = "open" | "accepted" | "rejected" | "implemented" | "archived";
export type RecommendationPriority = "low" | "medium" | "high" | "critical";

export interface SentimentCounts {
  positive: number;
  neutral: number;
  negative: number;
  mixed: number;
}

export interface TopicCount {
  topic: string;
  count: number;
}

export interface TermCount {
  term: string;
  count: number;
}

export interface VolumePoint {
  date: string;
  count: number;
}

export interface TrendItem {
  id: string;
  topic: string;
  current_count: number;
  previous_count: number;
  delta_ratio: number | null;
  direction: "rising" | "falling" | "stable" | "new";
  negative_share: number | null;
}

export interface ClusterItem {
  id: string;
  label: string;
  keywords: string[];
  feedback_count: number;
  sentiment_counts: Record<string, number>;
  avg_sentiment_score: number | null;
  representative_feedback_ids: string[];
}

export interface AnalysisRun {
  id: string;
  project_id: string;
  document_id: string | null;
  run_type?: string;
  model_provider: string | null;
  model_name: string | null;
  embedding_provider: string | null;
  embedding_model: string | null;
  pipeline_version: string | null;
  external_ai_used: boolean;
  cache_hits: number;
  cache_misses: number;
  processed_records: number;
  status: string;
  completed_at: string | null;
}

export interface ProjectAnalytics {
  project_id: string;
  project_name: string;
  total_feedback: number;
  analyzed_feedback: number;
  average_rating: number | null;
  open_recommendations: number;
  sentiment_counts: SentimentCounts;
  sentiment_distribution: Record<string, number>;
  top_topics: TopicCount[];
  common_positives: TermCount[];
  pain_points: TermCount[];
  volume_by_day: VolumePoint[];
  emerging_issues: TrendItem[];
  clusters: ClusterItem[];
  executive_summary: string | null;
  summary_is_model_generated: boolean;
  latest_run: AnalysisRun | null;
}

export interface ProjectBreakdownItem {
  project_id: string;
  project_name: string;
  total_feedback: number;
  average_rating: number | null;
  open_recommendations: number;
}

export interface OrganizationAnalytics {
  organization_id: string;
  project_count: number;
  total_feedback: number;
  analyzed_feedback: number;
  average_rating: number | null;
  open_recommendations: number;
  sentiment_counts: SentimentCounts;
  projects: ProjectBreakdownItem[];
}

export interface RecommendationEvidenceDetail {
  id: string;
  feedback_record_id: string;
  evidence_type: "supporting" | "contradicting" | "contextual";
  relevance_score: number | null;
  rationale: string | null;
  feedback_text: string;
  source_type: string;
  customer_name: string | null;
  external_id: string | null;
  rating: number | null;
  feedback_date: string | null;
  sentiment: string | null;
  sentiment_score: number | null;
  language: string | null;
  pii_detected: boolean;
  prompt_injection_flagged: boolean;
}

export interface RecommendationItem {
  id: string;
  project_id: string;
  analysis_run_id: string;
  title: string;
  description: string;
  category: string | null;
  priority: RecommendationPriority | null;
  status: RecommendationStatus;
  impact_estimation: string | null;
  confidence_score: number | null;
  evidence_count: number;
  is_model_generated: boolean;
  generated_at: string;
  updated_at: string;
  evidence?: RecommendationEvidenceDetail[] | null;
}

export interface AIPolicy {
  organization_id: string;
  allow_external_ai: boolean;
  allowed_providers: AllowedAIProvider[];
  redact_pii_before_external: boolean;
  retain_raw_output: boolean;
  updated_at: string | null;
}

export async function getOrganizationAnalytics(
  orgId: string
): Promise<OrganizationAnalytics> {
  return apiFetch<OrganizationAnalytics>(
    `/organizations/${encodeURIComponent(orgId)}/analytics`,
    { method: "GET" }
  );
}

export async function getProjectAnalytics(
  projectId: string,
  organizationId: string
): Promise<ProjectAnalytics> {
  return apiFetch<ProjectAnalytics>(
    `/projects/${encodeURIComponent(projectId)}/analytics`,
    { method: "GET", organizationId }
  );
}

export async function triggerAnalysisRun(
  projectId: string,
  organizationId: string,
  options: { prefer_external?: boolean; reprocess_existing?: boolean } = {}
): Promise<AnalysisRun> {
  return apiFetch<AnalysisRun>(
    `/projects/${encodeURIComponent(projectId)}/analysis-runs`,
    {
      method: "POST",
      body: JSON.stringify(options),
      organizationId,
    }
  );
}

export async function listAnalysisRuns(
  projectId: string,
  organizationId: string
): Promise<AnalysisRun[]> {
  return apiFetch<AnalysisRun[]>(
    `/projects/${encodeURIComponent(projectId)}/analysis-runs`,
    { method: "GET", organizationId }
  );
}

export async function listRecommendations(
  projectId: string,
  organizationId: string,
  filters: { status?: RecommendationStatus | ""; priority?: RecommendationPriority | "" } = {}
): Promise<RecommendationItem[]> {
  const qs = new URLSearchParams();
  if (filters.status) qs.set("status", filters.status);
  if (filters.priority) qs.set("priority", filters.priority);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiFetch<RecommendationItem[]>(
    `/projects/${encodeURIComponent(projectId)}/recommendations${suffix}`,
    { method: "GET", organizationId }
  );
}

export async function getRecommendationDetail(
  projectId: string,
  recommendationId: string,
  organizationId: string
): Promise<RecommendationItem> {
  return apiFetch<RecommendationItem>(
    `/projects/${encodeURIComponent(projectId)}/recommendations/${encodeURIComponent(recommendationId)}`,
    { method: "GET", organizationId }
  );
}

export async function updateRecommendationStatus(
  projectId: string,
  recommendationId: string,
  status: RecommendationStatus,
  organizationId: string
): Promise<RecommendationItem> {
  return apiFetch<RecommendationItem>(
    `/projects/${encodeURIComponent(projectId)}/recommendations/${encodeURIComponent(recommendationId)}`,
    {
      method: "PATCH",
      body: JSON.stringify({ status }),
      organizationId,
    }
  );
}

export async function getAIPolicy(orgId: string): Promise<AIPolicy> {
  return apiFetch<AIPolicy>(`/organizations/${encodeURIComponent(orgId)}/ai-policy`, {
    method: "GET",
  });
}

export async function updateAIPolicy(
  orgId: string,
  data: Partial<Pick<AIPolicy, "allow_external_ai" | "allowed_providers" | "redact_pii_before_external" | "retain_raw_output">>
): Promise<AIPolicy> {
  return apiFetch<AIPolicy>(`/organizations/${encodeURIComponent(orgId)}/ai-policy`, {
    method: "PATCH",
    body: JSON.stringify(data),
  });
}
