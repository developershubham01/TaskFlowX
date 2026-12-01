import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CalendarClock, Pause, Play, Plus, Trash2 } from 'lucide-react';
import { schedulesApi, workflowsApi } from '../api/endpoints';
import { ApiError } from '../api/client';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { useToastStore } from '../components/ToastProvider';
import { useActiveWorkspace } from '../hooks/useWorkspace';
import { describeCron, isValidCronSyntax } from '../lib/cron';
import type { MisfirePolicy, ScheduleRead } from '../types/api';

const TIMEZONES = [
  'UTC',
  'America/New_York',
  'Europe/London',
  'Asia/Kolkata',
  'Asia/Tokyo',
];

export default function SchedulesPage() {
  const queryClient = useQueryClient();
  const pushToast = useToastStore((s) => s.push);
  const { activeWorkspaceId, can } = useActiveWorkspace();

  const [createOpen, setCreateOpen] = useState(false);
  const [scheduleName, setScheduleName] = useState('Recurring Schedule');
  const [workflowId, setWorkflowId] = useState('');
  const [cronExpr, setCronExpr] = useState('*/15 * * * *');
  const [timezone, setTimezone] = useState('UTC');
  const [misfirePolicy, setMisfirePolicy] = useState<MisfirePolicy>('SKIP');
  const [deleteTarget, setDeleteTarget] = useState<ScheduleRead | null>(null);

  const workflowsQuery = useQuery({
    queryKey: ['workflows', activeWorkspaceId],
    queryFn: () =>
      workflowsApi.list(activeWorkspaceId!, { is_active: true, limit: 100 }),
    enabled: Boolean(activeWorkspaceId),
  });

  const schedulesQuery = useQuery({
    queryKey: ['schedules', activeWorkspaceId],
    queryFn: () => schedulesApi.listForWorkspace(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  const wfMap = useMemo(() => {
    const m = new Map<string, string>();
    for (const w of workflowsQuery.data ?? []) m.set(w.id, w.name);
    return m;
  }, [workflowsQuery.data]);

  const effectiveWorkflowId = workflowId || workflowsQuery.data?.[0]?.id || '';

  const createMutation = useMutation({
    mutationFn: () =>
      schedulesApi.create(effectiveWorkflowId, {
        name: scheduleName.trim() || 'Recurring Schedule',
        cron_expression: cronExpr.trim(),
        timezone,
        enabled: true,
        misfire_policy: misfirePolicy,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['schedules'] });
      setCreateOpen(false);
      pushToast({ variant: 'success', title: 'Schedule created' });
    },
    onError: (err) => {
      pushToast({
        variant: 'error',
        title: 'Failed to create schedule',
        description: err instanceof ApiError ? err.message : 'Unexpected error',
      });
    },
  });

  const toggleMutation = useMutation({
    mutationFn: (s: ScheduleRead) =>
      s.enabled ? schedulesApi.pause(s.id) : schedulesApi.resume(s.id),
    onSuccess: (s) => {
      void queryClient.invalidateQueries({ queryKey: ['schedules'] });
      pushToast({
        variant: 'success',
        title: s.enabled ? 'Schedule resumed' : 'Schedule paused',
      });
    },
    onError: (err) => {
      pushToast({
        variant: 'error',
        title: 'Action failed',
        description: err instanceof ApiError ? err.message : 'Unexpected error',
      });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (s: ScheduleRead) => schedulesApi.delete(s.id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['schedules'] });
      setDeleteTarget(null);
      pushToast({ variant: 'success', title: 'Schedule deleted' });
    },
    onError: (err) => {
      pushToast({
        variant: 'error',
        title: 'Delete failed',
        description: err instanceof ApiError ? err.message : 'Unexpected error',
      });
    },
  });

  const canManage = can('schedules:manage');

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">
            Cron Schedules
          </h1>
          <p className="mt-0.5 text-sm text-[var(--tfx-text-secondary)]">
            Timezone-aware recurring triggers. Backend scheduler remains
            authoritative for DST transitions.
          </p>
        </div>
        {canManage ? (
          <button
            type="button"
            onClick={() => {
              if (!workflowId && workflowsQuery.data?.[0]) {
                setWorkflowId(workflowsQuery.data[0].id);
              }
              setCreateOpen(true);
            }}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500"
          >
            <Plus className="h-4 w-4" />
            New Schedule
          </button>
        ) : null}
      </div>

      <div className="overflow-x-auto rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)]">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-[var(--tfx-border-subtle)] text-xs text-[var(--tfx-text-muted)]">
            <tr>
              <th className="px-4 py-3">Workflow</th>
              <th className="px-4 py-3">Cron</th>
              <th className="px-4 py-3">Timezone</th>
              <th className="px-4 py-3">Misfire</th>
              <th className="px-4 py-3">Next Fire</th>
              <th className="px-4 py-3">Status</th>
              {canManage ? (
                <th className="px-4 py-3 text-right">Actions</th>
              ) : null}
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--tfx-border-subtle)]">
            {(schedulesQuery.data ?? []).length === 0 ? (
              <tr>
                <td
                  colSpan={7}
                  className="px-4 py-8 text-center text-xs text-[var(--tfx-text-muted)]"
                >
                  No cron schedules configured in this workspace.
                </td>
              </tr>
            ) : (
              (schedulesQuery.data ?? []).map((s) => (
                <tr key={s.id} className="hover:bg-[var(--tfx-bg-elevated)]/40">
                  <td className="px-4 py-3 font-medium">
                    {wfMap.get(s.workflow_id) ?? s.workflow_id.slice(0, 8)}
                  </td>
                  <td className="px-4 py-3">
                    <div className="font-mono text-xs">{s.cron_expression}</div>
                    <div className="text-[11px] text-[var(--tfx-text-muted)]">
                      {describeCron(s.cron_expression)}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-xs">{s.timezone}</td>
                  <td className="px-4 py-3 font-mono text-xs">
                    {s.misfire_policy}
                  </td>
                  <td className="px-4 py-3 text-xs text-[var(--tfx-text-secondary)]">
                    {s.next_fire_at
                      ? new Date(s.next_fire_at).toLocaleString()
                      : 'Paused'}
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                        s.enabled
                          ? 'bg-green-500/15 text-green-400'
                          : 'bg-zinc-500/15 text-zinc-400'
                      }`}
                    >
                      {s.enabled ? 'Enabled' : 'Paused'}
                    </span>
                  </td>
                  {canManage ? (
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => toggleMutation.mutate(s)}
                          className="rounded border border-[var(--tfx-border-subtle)] p-1.5 hover:bg-[var(--tfx-bg-elevated)]"
                          aria-label={
                            s.enabled ? 'Pause schedule' : 'Resume schedule'
                          }
                        >
                          {s.enabled ? (
                            <Pause className="h-3.5 w-3.5" />
                          ) : (
                            <Play className="h-3.5 w-3.5" />
                          )}
                        </button>
                        <button
                          type="button"
                          onClick={() => setDeleteTarget(s)}
                          className="rounded border border-[var(--tfx-border-subtle)] p-1.5 text-red-400 hover:bg-red-500/10"
                          aria-label="Delete schedule"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </td>
                  ) : null}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* Create Schedule Modal */}
      {createOpen ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-md rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-6 shadow-xl">
            <div className="flex items-center gap-2">
              <CalendarClock className="h-5 w-5 text-indigo-400" />
              <h2 className="text-base font-semibold">Create Cron Schedule</h2>
            </div>
            <form
              className="mt-4 space-y-4 text-sm"
              onSubmit={(e) => {
                e.preventDefault();
                createMutation.mutate();
              }}
            >
              <div>
                <label className="block text-xs text-[var(--tfx-text-secondary)]">
                  Schedule Name
                </label>
                <input
                  required
                  value={scheduleName}
                  onChange={(e) => setScheduleName(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-3 py-2"
                />
              </div>
              <div>
                <label className="block text-xs text-[var(--tfx-text-secondary)]">
                  Workflow
                </label>
                <select
                  required
                  value={effectiveWorkflowId}
                  onChange={(e) => setWorkflowId(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-3 py-2"
                >
                  {(workflowsQuery.data ?? []).map((w) => (
                    <option key={w.id} value={w.id}>
                      {w.name}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs text-[var(--tfx-text-secondary)]">
                  Cron Expression
                </label>
                <input
                  required
                  value={cronExpr}
                  onChange={(e) => setCronExpr(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-3 py-2 font-mono"
                />
                <p className="mt-1 text-xs text-indigo-400">
                  {describeCron(cronExpr)}
                </p>
                {!isValidCronSyntax(cronExpr) ? (
                  <p className="mt-1 text-xs text-red-400">
                    Invalid 5-field cron expression
                  </p>
                ) : null}
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs text-[var(--tfx-text-secondary)]">
                    Timezone
                  </label>
                  <select
                    value={timezone}
                    onChange={(e) => setTimezone(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-3 py-2"
                  >
                    {TIMEZONES.map((tz) => (
                      <option key={tz} value={tz}>
                        {tz}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs text-[var(--tfx-text-secondary)]">
                    Misfire Policy
                  </label>
                  <select
                    value={misfirePolicy}
                    onChange={(e) =>
                      setMisfirePolicy(e.target.value as MisfirePolicy)
                    }
                    className="mt-1 w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-3 py-2"
                  >
                    <option value="SKIP">SKIP</option>
                    <option value="FIRE_ONCE">FIRE_ONCE</option>
                    <option value="CATCH_UP">CATCH_UP</option>
                  </select>
                </div>
              </div>

              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setCreateOpen(false)}
                  className="rounded-lg border border-[var(--tfx-border-subtle)] px-4 py-2 text-xs"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={
                    !effectiveWorkflowId ||
                    !isValidCronSyntax(cronExpr) ||
                    createMutation.isPending
                  }
                  className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white disabled:opacity-50"
                >
                  {createMutation.isPending ? 'Creating...' : 'Create Schedule'}
                </button>
              </div>
            </form>
          </div>
        </div>
      ) : null}

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        destructive
        title="Delete schedule?"
        description="This cron schedule will be permanently removed."
        confirmLabel="Delete"
        loading={deleteMutation.isPending}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={() => deleteTarget && deleteMutation.mutate(deleteTarget)}
      />
    </div>
  );
}
