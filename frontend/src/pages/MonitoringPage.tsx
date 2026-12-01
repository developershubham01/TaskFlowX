import { useQuery } from '@tanstack/react-query';
import { Activity, ExternalLink } from 'lucide-react';
import { monitoringApi } from '../api/endpoints';
import { useActiveWorkspace } from '../hooks/useWorkspace';
import { isAdminRole } from '../lib/rbac';
import { useAuthStore } from '../stores/authStore';

const GRAFANA_DASHBOARDS = [
  { uid: 'tfx-overview', title: '1. System Overview' },
  { uid: 'tfx-workers', title: '2. Distributed Worker Monitoring' },
  { uid: 'tfx-rabbitmq', title: '3. RabbitMQ & Dispatcher' },
  { uid: 'tfx-perf', title: '4. Workflow & Scheduler Performance' },
  { uid: 'tfx-api-ws', title: '5. API & WebSocket Monitoring' },
  { uid: 'tfx-db-redis', title: '6. Database, Redis & Event Relay' },
];

export default function MonitoringPage() {
  const { user } = useAuthStore();
  const { activeRole } = useActiveWorkspace();
  const isAdmin = Boolean(user?.is_superuser) || isAdminRole(activeRole);
  const grafanaBase =
    (import.meta.env.VITE_GRAFANA_URL as string | undefined) ??
    'http://127.0.0.1:3000';

  const healthQuery = useQuery({
    queryKey: ['health', 'ready'],
    queryFn: monitoringApi.healthReady,
    refetchInterval: 10_000,
  });

  const schedulerQuery = useQuery({
    queryKey: ['monitoring', 'scheduler'],
    queryFn: monitoringApi.scheduler,
    enabled: isAdmin,
    refetchInterval: 10_000,
  });

  const dispatcherQuery = useQuery({
    queryKey: ['monitoring', 'dispatcher'],
    queryFn: monitoringApi.dispatcher,
    enabled: isAdmin,
    refetchInterval: 10_000,
  });

  const deps = healthQuery.data?.dependencies ?? {};

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">
          System Monitoring
        </h1>
        <p className="mt-0.5 text-sm text-[var(--tfx-text-secondary)]">
          Live infrastructure readiness and links to provisioned Grafana
          dashboards.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[
          [
            'FastAPI API',
            healthQuery.data?.status === 'ready' ? 'up' : 'checking',
          ],
          ['PostgreSQL', deps.postgresql ?? 'unknown'],
          ['RabbitMQ', deps.rabbitmq ?? 'unknown'],
          ['Redis', deps.redis ?? 'unknown'],
        ].map(([name, status]) => (
          <div
            key={name}
            className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-4"
          >
            <div className="flex items-center justify-between text-xs text-[var(--tfx-text-muted)]">
              <span>{name}</span>
              <Activity className="h-4 w-4 text-indigo-400" />
            </div>
            <div
              className={`mt-2 text-lg font-semibold uppercase ${
                status === 'up' ? 'text-green-400' : 'text-amber-400'
              }`}
            >
              {status}
            </div>
          </div>
        ))}
      </div>

      {isAdmin ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <section className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-5">
            <h2 className="text-sm font-semibold">Scheduler Service</h2>
            <div className="mt-3 grid grid-cols-2 gap-3 text-xs">
              <div>Active runs: {schedulerQuery.data?.active_runs ?? 0}</div>
              <div>
                Enabled schedules: {schedulerQuery.data?.enabled_schedules ?? 0}
              </div>
            </div>
          </section>
          <section className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-5">
            <h2 className="text-sm font-semibold">Outbox Dispatcher</h2>
            <div className="mt-3 flex flex-wrap gap-4 text-xs">
              {Object.entries(dispatcherQuery.data?.outbox_by_status ?? {}).map(
                ([k, v]) => (
                  <span key={k}>
                    {k}: <strong>{v}</strong>
                  </span>
                ),
              )}
            </div>
          </section>
        </div>
      ) : null}

      <section className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-5">
        <h2 className="text-sm font-semibold">Grafana Dashboards</h2>
        <p className="mt-0.5 text-xs text-[var(--tfx-text-muted)]">
          Sign in to Grafana separately using your local monitoring credentials.
        </p>
        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {GRAFANA_DASHBOARDS.map((d) => (
            <a
              key={d.uid}
              href={`${grafanaBase}/d/${d.uid}`}
              target="_blank"
              rel="noreferrer"
              className="flex items-center justify-between rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-3.5 py-2.5 text-xs font-medium hover:border-indigo-500"
            >
              <span>{d.title}</span>
              <ExternalLink className="h-3.5 w-3.5 text-indigo-400" />
            </a>
          ))}
        </div>
      </section>
    </div>
  );
}
