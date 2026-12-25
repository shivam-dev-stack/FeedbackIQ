'use client';

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from 'react';
import { useRouter } from 'next/navigation';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { getMe, type MembershipSummary, type MeResponse, type OrgRole } from '@/lib/authApi';
import { listProjects, type Project } from '@/lib/projectApi';
import { ApiError, registerAuthFailureHandler } from '@/lib/api/client';
import { queryKeys } from '@/lib/queryKeys';

const ACTIVE_ORG_STORAGE_KEY = 'fiq_active_org_id';
const ACTIVE_PROJECT_STORAGE_KEY = 'fiq_active_project_id';

interface WorkspaceContextValue {
  user: MeResponse | null;
  memberships: MembershipSummary[];
  activeOrg: MembershipSummary | null;
  activeRole: OrgRole | null;
  projects: Project[];
  activeProject: Project | null;
  isLoading: boolean;
  isProjectsLoading: boolean;
  error: string | null;
  canManageProjects: boolean;
  canManageOrg: boolean;
  canManageMembers: boolean;
  setActiveOrg: (orgId: string) => void;
  setActiveProject: (projectId: string | null) => void;
  refreshWorkspace: (preferredOrgId?: string) => Promise<void>;
  refreshProjects: (orgId?: string) => Promise<void>;
}

const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);

function safeStorageGet(key: string): string | null {
  if (typeof window === 'undefined') return null;
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function safeStorageSet(key: string, value: string | null): void {
  if (typeof window === 'undefined') return;
  try {
    if (value === null) {
      window.localStorage.removeItem(key);
    } else {
      window.localStorage.setItem(key, value);
    }
  } catch {
    // Ignore storage quota or privacy-mode errors.
  }
}

export function WorkspaceProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const queryClient = useQueryClient();

  const [selectedOrgId, setSelectedOrgId] = useState<string | null>(() =>
    safeStorageGet(ACTIVE_ORG_STORAGE_KEY)
  );
  const [selectedProjectId, setSelectedProjectId] = useState<string | null>(() =>
    safeStorageGet(ACTIVE_PROJECT_STORAGE_KEY)
  );

  useEffect(() => {
    return registerAuthFailureHandler(() => {
      safeStorageSet(ACTIVE_ORG_STORAGE_KEY, null);
      safeStorageSet(ACTIVE_PROJECT_STORAGE_KEY, null);
      queryClient.clear();
      router.replace('/signin');
    });
  }, [queryClient, router]);

  const meQuery = useQuery({
    queryKey: queryKeys.me,
    queryFn: getMe,
    staleTime: 60 * 1000,
  });

  useEffect(() => {
    if (meQuery.error instanceof ApiError && (meQuery.error.status === 401 || meQuery.error.status === 403)) {
      safeStorageSet(ACTIVE_ORG_STORAGE_KEY, null);
      safeStorageSet(ACTIVE_PROJECT_STORAGE_KEY, null);
      queryClient.clear();
      router.replace('/signin');
    }
  }, [meQuery.error, queryClient, router]);

  const user = meQuery.data ?? null;
  const memberships = useMemo(() => user?.memberships ?? [], [user]);

  const activeOrg = useMemo(() => {
    if (memberships.length === 0) return null;
    return memberships.find((m) => m.organization_id === selectedOrgId) ?? memberships[0];
  }, [memberships, selectedOrgId]);

  const activeOrgId = activeOrg?.organization_id ?? null;

  useEffect(() => {
    if (activeOrgId) {
      safeStorageSet(ACTIVE_ORG_STORAGE_KEY, activeOrgId);
    }
  }, [activeOrgId]);

  const projectsQuery = useQuery({
    queryKey: queryKeys.projects(activeOrgId ?? ''),
    queryFn: () => listProjects(activeOrgId!),
    enabled: Boolean(activeOrgId),
    staleTime: 30 * 1000,
  });

  const projects = useMemo(() => projectsQuery.data ?? [], [projectsQuery.data]);

  const activeProject = useMemo(() => {
    if (projects.length === 0) return null;
    return projects.find((p) => p.id === selectedProjectId) ?? projects[0];
  }, [projects, selectedProjectId]);

  useEffect(() => {
    if (activeProject) {
      safeStorageSet(ACTIVE_PROJECT_STORAGE_KEY, activeProject.id);
    } else if (projectsQuery.isSuccess) {
      safeStorageSet(ACTIVE_PROJECT_STORAGE_KEY, null);
    }
  }, [activeProject, projectsQuery.isSuccess]);

  const setActiveOrg = useCallback(
    (orgId: string) => {
      if (!memberships.some((m) => m.organization_id === orgId)) return;
      setSelectedOrgId(orgId);
      safeStorageSet(ACTIVE_ORG_STORAGE_KEY, orgId);
      setSelectedProjectId(null);
      safeStorageSet(ACTIVE_PROJECT_STORAGE_KEY, null);
    },
    [memberships]
  );

  const setActiveProject = useCallback((projectId: string | null) => {
    setSelectedProjectId(projectId);
    safeStorageSet(ACTIVE_PROJECT_STORAGE_KEY, projectId);
  }, []);

  const refreshWorkspace = useCallback(
    async (preferredOrgId?: string) => {
      if (preferredOrgId) {
        setSelectedOrgId(preferredOrgId);
        safeStorageSet(ACTIVE_ORG_STORAGE_KEY, preferredOrgId);
      }
      const me = await queryClient.fetchQuery({
        queryKey: queryKeys.me,
        queryFn: getMe,
        staleTime: 0,
      });
      const targetOrgId =
        preferredOrgId ??
        selectedOrgId ??
        me.memberships[0]?.organization_id ??
        null;
      if (targetOrgId) {
        await queryClient.invalidateQueries({ queryKey: queryKeys.projects(targetOrgId) });
      }
    },
    [queryClient, selectedOrgId]
  );

  const refreshProjects = useCallback(
    async (orgId?: string) => {
      const targetOrgId = orgId ?? activeOrgId;
      if (!targetOrgId) return;
      await queryClient.invalidateQueries({ queryKey: queryKeys.projects(targetOrgId) });
    },
    [activeOrgId, queryClient]
  );

  const activeRole = activeOrg?.role ?? null;
  const canManageProjects = activeRole === 'owner' || activeRole === 'admin';
  const canManageOrg = activeRole === 'owner' || activeRole === 'admin';
  const canManageMembers = activeRole === 'owner' || activeRole === 'admin';

  const error =
    (meQuery.error && !(meQuery.error instanceof ApiError && (meQuery.error.status === 401 || meQuery.error.status === 403))
      ? meQuery.error instanceof Error
        ? meQuery.error.message
        : 'Unable to load workspace.'
      : null) ||
    (projectsQuery.error &&
    !(projectsQuery.error instanceof ApiError && (projectsQuery.error.status === 401 || projectsQuery.error.status === 403))
      ? projectsQuery.error instanceof Error
        ? projectsQuery.error.message
        : 'Unable to load projects.'
      : null);

  const value = useMemo<WorkspaceContextValue>(
    () => ({
      user,
      memberships,
      activeOrg,
      activeRole,
      projects,
      activeProject,
      isLoading: meQuery.isLoading,
      isProjectsLoading: projectsQuery.isLoading,
      error,
      canManageProjects,
      canManageOrg,
      canManageMembers,
      setActiveOrg,
      setActiveProject,
      refreshWorkspace,
      refreshProjects,
    }),
    [
      user,
      memberships,
      activeOrg,
      activeRole,
      projects,
      activeProject,
      meQuery.isLoading,
      projectsQuery.isLoading,
      error,
      canManageProjects,
      canManageOrg,
      canManageMembers,
      setActiveOrg,
      setActiveProject,
      refreshWorkspace,
      refreshProjects,
    ]
  );

  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>;
}

export function useWorkspace(): WorkspaceContextValue {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) {
    throw new Error('useWorkspace must be used within a WorkspaceProvider');
  }
  return ctx;
}
