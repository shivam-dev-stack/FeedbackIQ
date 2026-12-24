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
import { getMe, type MembershipSummary, type MeResponse, type OrgRole } from '@/lib/authApi';
import { listProjects, type Project } from '@/lib/projectApi';
import { ApiError, registerAuthFailureHandler } from '@/lib/api/client';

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
  const [user, setUser] = useState<MeResponse | null>(null);
  const [activeOrgId, setActiveOrgId] = useState<string | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [activeProjectId, setActiveProjectId] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isProjectsLoading, setIsProjectsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadProjectsForOrg = useCallback(async (orgId: string) => {
    setIsProjectsLoading(true);
    try {
      const items = await listProjects(orgId);
      setProjects(items);
      const storedProjectId = safeStorageGet(ACTIVE_PROJECT_STORAGE_KEY);
      const validStored = items.find((p) => p.id === storedProjectId);
      const nextProjectId = validStored?.id ?? items[0]?.id ?? null;
      setActiveProjectId(nextProjectId);
      safeStorageSet(ACTIVE_PROJECT_STORAGE_KEY, nextProjectId);
    } catch (err) {
      if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
        setProjects([]);
        setActiveProjectId(null);
      } else {
        setError(err instanceof Error ? err.message : 'Unable to load projects.');
      }
    } finally {
      setIsProjectsLoading(false);
    }
  }, []);

  const refreshWorkspace = useCallback(
    async (preferredOrgId?: string) => {
      setIsLoading(true);
      setError(null);
      try {
        const me = await getMe();
        setUser(me);

        const storedOrgId = preferredOrgId ?? safeStorageGet(ACTIVE_ORG_STORAGE_KEY);
        const matchedOrg = me.memberships.find((m) => m.organization_id === storedOrgId);
        const nextOrgId = matchedOrg?.organization_id ?? me.memberships[0]?.organization_id ?? null;

        setActiveOrgId(nextOrgId);
        safeStorageSet(ACTIVE_ORG_STORAGE_KEY, nextOrgId);

        if (nextOrgId) {
          await loadProjectsForOrg(nextOrgId);
        } else {
          setProjects([]);
          setActiveProjectId(null);
        }
      } catch (err) {
        if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
          safeStorageSet(ACTIVE_ORG_STORAGE_KEY, null);
          safeStorageSet(ACTIVE_PROJECT_STORAGE_KEY, null);
          router.replace('/signin');
          return;
        }
        setError(err instanceof Error ? err.message : 'Unable to load workspace.');
      } finally {
        setIsLoading(false);
      }
    },
    [loadProjectsForOrg, router]
  );

  useEffect(() => {
    let cancelled = false;
    const unregister = registerAuthFailureHandler(() => {
      safeStorageSet(ACTIVE_ORG_STORAGE_KEY, null);
      safeStorageSet(ACTIVE_PROJECT_STORAGE_KEY, null);
      router.replace('/signin');
    });

    (async () => {
      try {
        const me = await getMe();
        if (cancelled) return;
        setUser(me);

        const storedOrgId = safeStorageGet(ACTIVE_ORG_STORAGE_KEY);
        const matchedOrg = me.memberships.find((m) => m.organization_id === storedOrgId);
        const nextOrgId = matchedOrg?.organization_id ?? me.memberships[0]?.organization_id ?? null;

        setActiveOrgId(nextOrgId);
        safeStorageSet(ACTIVE_ORG_STORAGE_KEY, nextOrgId);

        if (nextOrgId) {
          const items = await listProjects(nextOrgId);
          if (cancelled) return;
          setProjects(items);
          const storedProjectId = safeStorageGet(ACTIVE_PROJECT_STORAGE_KEY);
          const validStored = items.find((p) => p.id === storedProjectId);
          const nextProjectId = validStored?.id ?? items[0]?.id ?? null;
          setActiveProjectId(nextProjectId);
          safeStorageSet(ACTIVE_PROJECT_STORAGE_KEY, nextProjectId);
        } else {
          setProjects([]);
          setActiveProjectId(null);
        }
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
          safeStorageSet(ACTIVE_ORG_STORAGE_KEY, null);
          safeStorageSet(ACTIVE_PROJECT_STORAGE_KEY, null);
          router.replace('/signin');
          return;
        }
        setError(err instanceof Error ? err.message : 'Unable to load workspace.');
      } finally {
        if (!cancelled) {
          setIsLoading(false);
        }
      }
    })();

    return () => {
      cancelled = true;
      unregister();
    };
  }, [router]);

  const setActiveOrg = useCallback(
    (orgId: string) => {
      if (!user?.memberships.some((m) => m.organization_id === orgId)) return;
      setActiveOrgId(orgId);
      safeStorageSet(ACTIVE_ORG_STORAGE_KEY, orgId);
      setActiveProjectId(null);
      safeStorageSet(ACTIVE_PROJECT_STORAGE_KEY, null);
      void loadProjectsForOrg(orgId);
    },
    [loadProjectsForOrg, user]
  );

  const setActiveProject = useCallback((projectId: string | null) => {
    setActiveProjectId(projectId);
    safeStorageSet(ACTIVE_PROJECT_STORAGE_KEY, projectId);
  }, []);

  const refreshProjects = useCallback(
    async (orgId?: string) => {
      const targetOrgId = orgId ?? activeOrgId;
      if (!targetOrgId) return;
      await loadProjectsForOrg(targetOrgId);
    },
    [activeOrgId, loadProjectsForOrg]
  );

  const memberships = useMemo(() => user?.memberships ?? [], [user]);
  const activeOrg = useMemo(
    () => memberships.find((m) => m.organization_id === activeOrgId) ?? null,
    [memberships, activeOrgId]
  );
  const activeRole = activeOrg?.role ?? null;
  const activeProject = useMemo(
    () => projects.find((p) => p.id === activeProjectId) ?? null,
    [projects, activeProjectId]
  );

  const canManageProjects = activeRole === 'owner' || activeRole === 'admin';
  const canManageOrg = activeRole === 'owner' || activeRole === 'admin';
  const canManageMembers = activeRole === 'owner' || activeRole === 'admin';

  const value = useMemo<WorkspaceContextValue>(
    () => ({
      user,
      memberships,
      activeOrg,
      activeRole,
      projects,
      activeProject,
      isLoading,
      isProjectsLoading,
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
      isLoading,
      isProjectsLoading,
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
