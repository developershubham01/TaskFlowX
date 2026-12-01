import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Settings } from 'lucide-react';
import { workspacesApi } from '../api/endpoints';
import { ApiError } from '../api/client';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { useToastStore } from '../components/ToastProvider';
import { useActiveWorkspace } from '../hooks/useWorkspace';
import { useUiStore } from '../stores/uiStore';

export default function SettingsPage() {
  const queryClient = useQueryClient();
  const pushToast = useToastStore((s) => s.push);
  const { activeWorkspace, can } = useActiveWorkspace();
  const { theme, setTheme, autoRefreshSeconds, setAutoRefreshSeconds } =
    useUiStore();

  const [wsNameDraft, setWsNameDraft] = useState<string | null>(null);
  const [wsDescDraft, setWsDescDraft] = useState<string | null>(null);
  const [confirmArchive, setConfirmArchive] = useState(false);

  const wsName = wsNameDraft ?? activeWorkspace?.name ?? '';
  const wsDesc = wsDescDraft ?? activeWorkspace?.description ?? '';

  const updateMutation = useMutation({
    mutationFn: () =>
      workspacesApi.update(activeWorkspace!.id, {
        name: wsName.trim(),
        description: wsDesc.trim() || null,
      }),
    onSuccess: () => {
      setWsNameDraft(null);
      setWsDescDraft(null);
      void queryClient.invalidateQueries({ queryKey: ['workspaces'] });
      pushToast({ variant: 'success', title: 'Workspace updated' });
    },
    onError: (err) => {
      pushToast({
        variant: 'error',
        title: 'Update failed',
        description: err instanceof ApiError ? err.message : 'Unexpected error',
      });
    },
  });

  const archiveMutation = useMutation({
    mutationFn: () => workspacesApi.archive(activeWorkspace!.id),
    onSuccess: () => {
      setConfirmArchive(false);
      void queryClient.invalidateQueries({ queryKey: ['workspaces'] });
      pushToast({ variant: 'success', title: 'Workspace archived' });
    },
    onError: (err) => {
      pushToast({
        variant: 'error',
        title: 'Archive failed',
        description: err instanceof ApiError ? err.message : 'Unexpected error',
      });
    },
  });

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div className="flex items-center gap-2.5">
        <Settings className="h-6 w-6 text-indigo-400" />
        <h1 className="text-2xl font-semibold tracking-tight">Settings</h1>
      </div>

      {/* UI Preferences */}
      <section className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-6">
        <h2 className="text-base font-semibold">Interface Preferences</h2>
        <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label className="block text-xs text-[var(--tfx-text-secondary)]">
              Theme
            </label>
            <select
              value={theme}
              onChange={(e) => setTheme(e.target.value as 'dark' | 'light')}
              className="mt-1 w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-3 py-2 text-sm"
            >
              <option value="dark">Dark (#09090B)</option>
              <option value="light">Light (#F8FAFC)</option>
            </select>
          </div>
          <div>
            <label className="block text-xs text-[var(--tfx-text-secondary)]">
              Dashboard Auto-Refresh
            </label>
            <select
              value={autoRefreshSeconds}
              onChange={(e) => setAutoRefreshSeconds(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-3 py-2 text-sm"
            >
              <option value={0}>Off</option>
              <option value={10}>Every 10s</option>
              <option value={15}>Every 15s</option>
              <option value={30}>Every 30s</option>
            </select>
          </div>
        </div>
      </section>

      {/* Workspace Settings */}
      {activeWorkspace && can('workspace:update') ? (
        <section className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-6">
          <h2 className="text-base font-semibold">Workspace Settings</h2>
          <form
            className="mt-4 space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              updateMutation.mutate();
            }}
          >
            <div>
              <label className="block text-xs text-[var(--tfx-text-secondary)]">
                Workspace Name
              </label>
              <input
                value={wsName}
                onChange={(e) => setWsNameDraft(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs text-[var(--tfx-text-secondary)]">
                Description
              </label>
              <textarea
                rows={3}
                value={wsDesc}
                onChange={(e) => setWsDescDraft(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-3 py-2 text-sm"
              />
            </div>
            <div className="flex items-center justify-between">
              <button
                type="submit"
                disabled={updateMutation.isPending}
                className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-500"
              >
                Save Workspace
              </button>
              {can('workspace:delete') ? (
                <button
                  type="button"
                  onClick={() => setConfirmArchive(true)}
                  className="rounded-lg border border-red-500/40 px-4 py-2 text-xs font-medium text-red-400 hover:bg-red-500/10"
                >
                  Archive Workspace
                </button>
              ) : null}
            </div>
          </form>
        </section>
      ) : null}

      <ConfirmDialog
        open={confirmArchive}
        destructive
        title="Archive workspace?"
        description="Archived workspaces cannot execute new runs. Active runs must finish first."
        confirmLabel="Archive"
        loading={archiveMutation.isPending}
        onCancel={() => setConfirmArchive(false)}
        onConfirm={() => archiveMutation.mutate()}
      />
    </div>
  );
}
