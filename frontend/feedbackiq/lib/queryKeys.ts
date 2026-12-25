import type { FeedbackSourceType } from './feedbackApi';
import type { RecommendationPriority, RecommendationStatus } from './analyticsApi';

/**
 * Centralized, tenant-scoped TanStack Query keys.
 * Every organization- or project-owned key includes orgId so cached data is strictly isolated.
 */
export const queryKeys = {
  me: ['me'] as const,
  projects: (orgId: string) => ['org', orgId, 'projects'] as const,
  orgAnalytics: (orgId: string) => ['org', orgId, 'analytics'] as const,
  projectAnalytics: (orgId: string, projectId: string) =>
    ['org', orgId, 'project', projectId, 'analytics'] as const,
  analysisRuns: (orgId: string, projectId: string) =>
    ['org', orgId, 'project', projectId, 'analysis-runs'] as const,
  recommendations: (
    orgId: string,
    projectId: string,
    filters: { status?: RecommendationStatus | ''; priority?: RecommendationPriority | '' }
  ) =>
    [
      'org',
      orgId,
      'project',
      projectId,
      'recommendations',
      filters.status || 'all',
      filters.priority || 'all',
    ] as const,
  recommendationDetail: (orgId: string, projectId: string, recommendationId: string) =>
    ['org', orgId, 'project', projectId, 'recommendation', recommendationId] as const,
  feedback: (
    orgId: string,
    projectId: string,
    params: { page: number; pageSize: number; search: string; sourceType: FeedbackSourceType | '' }
  ) =>
    [
      'org',
      orgId,
      'project',
      projectId,
      'feedback',
      params.page,
      params.pageSize,
      params.search.trim(),
      params.sourceType || 'all',
    ] as const,
  documents: (orgId: string, projectId: string) =>
    ['org', orgId, 'project', projectId, 'documents'] as const,
  orgMembers: (orgId: string) => ['org', orgId, 'members'] as const,
  aiPolicy: (orgId: string) => ['org', orgId, 'ai-policy'] as const,
  retentionPolicy: (orgId: string) => ['org', orgId, 'retention-policy'] as const,
  auditLogs: (orgId: string) => ['org', orgId, 'audit-logs'] as const,
  plans: ['plans'] as const,
  billing: (orgId: string) => ['org', orgId, 'billing'] as const,
  creditLedger: (orgId: string) => ['org', orgId, 'billing', 'ledger'] as const,
};
