import { useQuery } from '@tanstack/react-query';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { ExternalLink, Layers } from 'lucide-react';
import { monitoringApi } from '../api/endpoints';
import { useActiveWorkspace } from '../hooks/useWorkspace';
import { isAdminRole } from '../lib/rbac';
import { useAuthStore } from '../stores/authStore';

export default function QueuesPage() {
  const { user } = useAuthStore();
  const { activeRole } = useActiveWorkspace();
  const isAdmin = Boolean(user?.is_superuser) || isAdminRole(activeRole);
  const rmqUrl =
    (import.meta.env.VITE_RABBITMQ_MGMT_URL as string | undefined) ??
    'http://127.0.0.1:15672';

  const queuesQuery = useQuery({
    queryKey: ['monitoring', 'queues'],
    queryFn: monitoringApi.queues,
    enabled: isAdmin,
    refetchInterval: 10_000,
  });

  const dispatcherQuery = useQuery({
    queryKey: ['monitoring', 'dispatcher'],
    queryFn: monitoringApi.dispatcher,
    enabled: isAdmin,
    refetchInterval: 10_000,
  });

  if (!isAdmin) {
    return (
      <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-6 text-sm text-amber-400">
        Queue and outbox monitoring is restricted to workspace admins and
        owners.
      </div>
    );
  }

  const byPriority = queuesQuery.data?.queued_tasks_by_priority ?? {};
  const priorityData = ['CRITICAL', 'HIGH', 'NORMAL', 'LOW'].map((p) => ({
    priority: p,
    queued: byPriority[p] ?? 0,
  }));
  const outbox = dispatcherQuery.data?.outbox_by_status ?? {};

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">
            Message Queues & Outbox
          </h1>
          <p className="mt-0.5 text-sm text-[var(--tfx-text-secondary)]">
            Priority task queue depths and transactional outbox dispatcher
            backlog.
          </p>
        </div>

        <a
          href={rmqUrl}
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] px-3 py-1.5 text-xs font-medium hover:border-indigo-500"
        >
          <ExternalLink className="h-3.5 w-3.5" />
          RabbitMQ Management UI
        </a>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
        {(['PENDING', 'PROCESSING', 'PUBLISHED', 'DEAD'] as const).map((st) => (
          <div
            key={st}
            className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-4"
          >
            <div className="flex items-center justify-between text-xs text-[var(--tfx-text-muted)]">
              <span>Outbox {st}</span>
              <Layers className="h-4 w-4 text-indigo-400" />
            </div>
            <div className="mt-2 text-2xl font-semibold">{outbox[st] ?? 0}</div>
          </div>
        ))}
      </div>

      <section className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-5">
        <h2 className="text-sm font-semibold">Queued Tasks by Priority</h2>
        <p className="text-xs text-[var(--tfx-text-muted)]">
          Total queued: {queuesQuery.data?.total_queued ?? 0}
        </p>
        <div className="mt-4 h-64">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={priorityData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#27272a" />
              <XAxis dataKey="priority" stroke="#71717a" fontSize={12} />
              <YAxis stroke="#71717a" fontSize={12} allowDecimals={false} />
              <Tooltip />
              <Bar dataKey="queued" fill="#6366f1" name="Queued Tasks" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>
    </div>
  );
}
