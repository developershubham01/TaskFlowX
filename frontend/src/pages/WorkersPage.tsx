import { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Cpu, LayoutGrid, List } from 'lucide-react';
import { monitoringApi } from '../api/endpoints';
import { StatusBadge } from '../components/StatusBadge';
import { useWebSocketStream } from '../hooks/useWebSocketStream';
import { useActiveWorkspace } from '../hooks/useWorkspace';
import { isAdminRole } from '../lib/rbac';
import { useAuthStore } from '../stores/authStore';

export default function WorkersPage() {
  const queryClient = useQueryClient();
  const { user } = useAuthStore();
  const { activeRole } = useActiveWorkspace();
  const isAdmin = Boolean(user?.is_superuser) || isAdminRole(activeRole);
  const [view, setView] = useState<'cards' | 'table'>('cards');

  const workersQuery = useQuery({
    queryKey: ['monitoring', 'workers'],
    queryFn: monitoringApi.workers,
    enabled: isAdmin,
    refetchInterval: 10_000,
  });

  const wsStatus = useWebSocketStream({
    enabled: isAdmin,
    scope: 'workers',
    resourceId: null,
    onEvent: () => {
      void queryClient.invalidateQueries({
        queryKey: ['monitoring', 'workers'],
      });
    },
  });

  if (!isAdmin) {
    return (
      <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-6 text-sm text-amber-400">
        Worker fleet monitoring is restricted to workspace admins and owners.
      </div>
    );
  }

  const workers = workersQuery.data ?? [];
  const counts = {
    total: workers.length,
    online: workers.filter((w) => w.status === 'ONLINE').length,
    busy: workers.filter((w) => w.status === 'BUSY').length,
    offline: workers.filter((w) => w.status === 'OFFLINE').length,
    draining: workers.filter((w) => w.status === 'DRAINING').length,
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">
            Distributed Worker Fleet
          </h1>
          <p className="mt-0.5 text-sm text-[var(--tfx-text-secondary)]">
            Read-only live fleet telemetry ({wsStatus}). Scaling is managed via
            Docker/Kubernetes.
          </p>
        </div>

        <div className="inline-flex rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-0.5">
          <button
            type="button"
            onClick={() => setView('cards')}
            className={`rounded-md p-1.5 ${view === 'cards' ? 'bg-indigo-600 text-white' : ''}`}
            aria-label="Card view"
          >
            <LayoutGrid className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={() => setView('table')}
            className={`rounded-md p-1.5 ${view === 'table' ? 'bg-indigo-600 text-white' : ''}`}
            aria-label="Table view"
          >
            <List className="h-4 w-4" />
          </button>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
        {(
          [
            ['Total', counts.total],
            ['Online', counts.online],
            ['Busy', counts.busy],
            ['Draining', counts.draining],
            ['Offline', counts.offline],
          ] as const
        ).map(([label, val]) => (
          <div
            key={label}
            className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-4"
          >
            <div className="text-xs text-[var(--tfx-text-muted)]">{label}</div>
            <div className="mt-1 text-2xl font-semibold">{val}</div>
          </div>
        ))}
      </div>

      {view === 'cards' ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
          {workers.map((w) => {
            const util =
              w.max_concurrency > 0
                ? Math.round((w.active_tasks / w.max_concurrency) * 100)
                : 0;
            return (
              <div
                key={w.id}
                className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-4"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Cpu className="h-4 w-4 text-indigo-400" />
                    <span className="font-mono text-xs font-semibold">
                      {w.worker_key}
                    </span>
                  </div>
                  <StatusBadge status={w.status} />
                </div>
                <div className="mt-3 space-y-1.5 text-xs text-[var(--tfx-text-secondary)]">
                  <div>Host: {w.hostname}</div>
                  <div>Version: {w.worker_version}</div>
                  <div>
                    Utilization: {w.active_tasks} / {w.max_concurrency} ({util}
                    %)
                  </div>
                  <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--tfx-bg-base)]">
                    <div
                      className="h-full bg-indigo-500"
                      style={{ width: `${Math.min(100, util)}%` }}
                    />
                  </div>
                  <div className="text-[11px] text-[var(--tfx-text-muted)]">
                    Last heartbeat:{' '}
                    {new Date(w.last_heartbeat_at).toLocaleString()}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)]">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-[var(--tfx-border-subtle)] text-xs text-[var(--tfx-text-muted)]">
              <tr>
                <th className="px-4 py-3">Worker Key</th>
                <th className="px-4 py-3">Hostname</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Concurrency</th>
                <th className="px-4 py-3">Last Heartbeat</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--tfx-border-subtle)]">
              {workers.map((w) => (
                <tr key={w.id}>
                  <td className="px-4 py-3 font-mono text-xs">
                    {w.worker_key}
                  </td>
                  <td className="px-4 py-3 text-xs">{w.hostname}</td>
                  <td className="px-4 py-3">
                    <StatusBadge status={w.status} />
                  </td>
                  <td className="px-4 py-3 font-mono text-xs">
                    {w.active_tasks} / {w.max_concurrency}
                  </td>
                  <td className="px-4 py-3 text-xs text-[var(--tfx-text-muted)]">
                    {new Date(w.last_heartbeat_at).toLocaleString()}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
