import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Trash2, UserPlus, Users } from 'lucide-react';
import { workspacesApi } from '../api/endpoints';
import { ApiError } from '../api/client';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { useToastStore } from '../components/ToastProvider';
import { useActiveWorkspace } from '../hooks/useWorkspace';
import type { MemberRead } from '../types/api';

const ROLES = ['owner', 'admin', 'developer', 'viewer'] as const;

export default function TeamPage() {
  const queryClient = useQueryClient();
  const pushToast = useToastStore((s) => s.push);
  const { activeWorkspaceId, activeWorkspace, can } = useActiveWorkspace();

  const [email, setEmail] = useState('');
  const [roleName, setRoleName] = useState('developer');
  const [removeTarget, setRemoveTarget] = useState<MemberRead | null>(null);

  const membersQuery = useQuery({
    queryKey: ['workspace-members', activeWorkspaceId],
    queryFn: () => workspacesApi.listMembers(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  const addMutation = useMutation({
    mutationFn: () =>
      workspacesApi.addMember(activeWorkspaceId!, {
        email: email.trim(),
        role_name: roleName,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: ['workspace-members', activeWorkspaceId],
      });
      setEmail('');
      pushToast({ variant: 'success', title: 'Member added' });
    },
    onError: (err) => {
      pushToast({
        variant: 'error',
        title: 'Could not add member',
        description: err instanceof ApiError ? err.message : 'Unexpected error',
      });
    },
  });

  const updateRoleMutation = useMutation({
    mutationFn: ({ userId, nextRole }: { userId: string; nextRole: string }) =>
      workspacesApi.updateMemberRole(activeWorkspaceId!, userId, nextRole),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: ['workspace-members', activeWorkspaceId],
      });
      pushToast({ variant: 'success', title: 'Role updated' });
    },
    onError: (err) => {
      pushToast({
        variant: 'error',
        title: 'Role update failed',
        description: err instanceof ApiError ? err.message : 'Unexpected error',
      });
    },
  });

  const removeMutation = useMutation({
    mutationFn: (m: MemberRead) =>
      workspacesApi.removeMember(activeWorkspaceId!, m.user_id),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: ['workspace-members', activeWorkspaceId],
      });
      setRemoveTarget(null);
      pushToast({ variant: 'success', title: 'Member removed' });
    },
    onError: (err) => {
      pushToast({
        variant: 'error',
        title: 'Could not remove member',
        description: err instanceof ApiError ? err.message : 'Unexpected error',
      });
    },
  });

  const canManage = can('members:manage');

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-3">
        <Users className="h-6 w-6 text-indigo-400" />
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">
            Team Management
          </h1>
          <p className="text-sm text-[var(--tfx-text-secondary)]">
            Workspace: {activeWorkspace?.name ?? '—'}
          </p>
        </div>
      </div>

      {canManage ? (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            addMutation.mutate();
          }}
          className="flex flex-wrap items-end gap-3 rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-4"
        >
          <div className="min-w-[220px] flex-1">
            <label className="block text-xs text-[var(--tfx-text-secondary)]">
              User Email
            </label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="teammate@company.com"
              className="mt-1 w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-3 py-1.5 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs text-[var(--tfx-text-secondary)]">
              Role
            </label>
            <select
              value={roleName}
              onChange={(e) => setRoleName(e.target.value)}
              className="mt-1 rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-3 py-1.5 text-sm capitalize"
            >
              {ROLES.map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </select>
          </div>
          <button
            type="submit"
            disabled={addMutation.isPending}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-500"
          >
            <UserPlus className="h-3.5 w-3.5" />
            Add Member
          </button>
        </form>
      ) : null}

      <div className="overflow-x-auto rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)]">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-[var(--tfx-border-subtle)] text-xs text-[var(--tfx-text-muted)]">
            <tr>
              <th className="px-4 py-3">User</th>
              <th className="px-4 py-3">Email</th>
              <th className="px-4 py-3">Role</th>
              <th className="px-4 py-3">Joined</th>
              {canManage ? (
                <th className="px-4 py-3 text-right">Actions</th>
              ) : null}
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--tfx-border-subtle)]">
            {(membersQuery.data ?? []).map((m) => (
              <tr key={m.user_id}>
                <td className="px-4 py-3 font-medium">
                  {m.full_name}{' '}
                  <span className="font-mono text-xs text-[var(--tfx-text-muted)]">
                    @{m.username}
                  </span>
                </td>
                <td className="px-4 py-3 text-xs">{m.email}</td>
                <td className="px-4 py-3">
                  {canManage ? (
                    <select
                      aria-label={`Role for ${m.username}`}
                      value={m.role_name}
                      onChange={(e) =>
                        updateRoleMutation.mutate({
                          userId: m.user_id,
                          nextRole: e.target.value,
                        })
                      }
                      className="rounded border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-2 py-1 text-xs capitalize"
                    >
                      {ROLES.map((r) => (
                        <option key={r} value={r}>
                          {r}
                        </option>
                      ))}
                    </select>
                  ) : (
                    <span className="capitalize text-xs font-medium text-indigo-400">
                      {m.role_name}
                    </span>
                  )}
                </td>
                <td className="px-4 py-3 text-xs text-[var(--tfx-text-muted)]">
                  {new Date(m.created_at).toLocaleDateString()}
                </td>
                {canManage ? (
                  <td className="px-4 py-3 text-right">
                    <button
                      type="button"
                      onClick={() => setRemoveTarget(m)}
                      className="rounded p-1.5 text-red-400 hover:bg-red-500/10"
                      aria-label={`Remove ${m.username}`}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </td>
                ) : null}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <ConfirmDialog
        open={Boolean(removeTarget)}
        destructive
        title="Remove member?"
        description={`Remove ${removeTarget?.email ?? ''} from this workspace?`}
        confirmLabel="Remove"
        loading={removeMutation.isPending}
        onCancel={() => setRemoveTarget(null)}
        onConfirm={() => removeTarget && removeMutation.mutate(removeTarget)}
      />
    </div>
  );
}
