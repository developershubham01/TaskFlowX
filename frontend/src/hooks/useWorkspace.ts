import { useEffect } from 'react';
import { useQuery } from '@tanstack/react-query';
import { workspacesApi } from '../api/endpoints';
import { hasPermission, type Permission } from '../lib/rbac';
import { useAuthStore } from '../stores/authStore';

export function useActiveWorkspace() {
  const {
    user,
    isAuthenticated,
    activeWorkspaceId,
    activeRole,
    setActiveWorkspace,
    setActiveRole,
  } = useAuthStore();

  const workspacesQuery = useQuery({
    queryKey: ['workspaces'],
    queryFn: workspacesApi.list,
    enabled: isAuthenticated,
    staleTime: 30_000,
  });

  useEffect(() => {
    const list = workspacesQuery.data;
    if (!list || list.length === 0) return;
    if (!activeWorkspaceId || !list.some((w) => w.id === activeWorkspaceId)) {
      setActiveWorkspace(list[0].id, null);
    }
  }, [workspacesQuery.data, activeWorkspaceId, setActiveWorkspace]);

  const membersQuery = useQuery({
    queryKey: ['workspace-members', activeWorkspaceId],
    queryFn: () => workspacesApi.listMembers(activeWorkspaceId!),
    enabled: isAuthenticated && Boolean(activeWorkspaceId),
    staleTime: 30_000,
  });

  useEffect(() => {
    if (!user || !membersQuery.data) return;
    const me = membersQuery.data.find((m) => m.user_id === user.id);
    setActiveRole(me ? me.role_name : null);
  }, [user, membersQuery.data, setActiveRole]);

  const activeWorkspace =
    workspacesQuery.data?.find((w) => w.id === activeWorkspaceId) ?? null;

  return {
    workspaces: workspacesQuery.data ?? [],
    isLoadingWorkspaces: workspacesQuery.isLoading,
    activeWorkspace,
    activeWorkspaceId,
    activeRole,
    can: (perm: Permission) =>
      Boolean(user?.is_superuser) || hasPermission(activeRole, perm),
  };
}
