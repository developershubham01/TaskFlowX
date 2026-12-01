import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  Activity,
  CalendarClock,
  CheckCircle2,
  Cpu,
  GitBranch,
  Play,
  RefreshCw,
  XCircle,
} from 'lucide-react';
import {
  monitoringApi,
  runsApi,
  schedulesApi,
  workflowsApi,
} from '../api/endpoints';
import { StatusBadge } from '../components/StatusBadge';
import { useActiveWorkspace } from '../hooks/useWorkspace';
import { isAdminRole } from '../lib/rbac';
import { useAuthStore } from '../stores/authStore';
import { useUiStore } from '../stores/uiStore';

type DateRangeKey = '24h' | '7d' | '30d' | 'all';

const PIE_COLORS: Record<string, string> = {
  SUCCEEDED: '#22c55e',
  FAILED: '#ef4444',
  RUNNING: '#f59e0b',
  QUEUED: '#8b5cf6',
  PENDING: '#71717a',
  CANCELLED: '#52525b',
};

export default function OverviewPage() {
  const { user } = useAuthStore();
  const { activeWorkspaceId, activeWorkspace, activeRole } =
    useActiveWorkspace();
  const autoRefreshSeconds = useUiStore((s) => s.autoRefreshSeconds);
  const [range, setRange] = useState<DateRangeKey>('7d');
  const [anchorMs, setAnchorMs] = useState(() => Date.now());
  const isAdmin = Boolean(user?.is_superuser) || isAdminRole(activeRole);
  const refetchInterval =
    autoRefreshSeconds > 0 ? autoRefreshSeconds * 1000 : false;

  const overviewQuery = useQuery({
    queryKey: ['monitoring', 'overview'],
    queryFn: monitoringApi.overview,
    refetchInterval,
  });

  const wsMonitoringQuery = useQuery({
    queryKey: ['monitoring', 'workspace', activeWorkspaceId],
    queryFn: () => monitoringApi.workspace(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
    refetchInterval,
  });

  const workflowsQuery = useQuery({
    queryKey: ['workflows', activeWorkspaceId],
    queryFn: () => workflowsApi.list(activeWorkspaceId!, { limit: 100 }),
    enabled: Boolean(activeWorkspaceId),
    refetchInterval,
  });

  const runsQuery = useQuery({
    queryKey: ['runs', 'workspace', activeWorkspaceId],
    queryFn: () => runsApi.listForWorkspace(activeWorkspaceId!, { limit: 100 }),
    enabled: Boolean(activeWorkspaceId),
    refetchInterval,
  });

  const schedulesQuery = useQuery({
    queryKey: ['schedules', 'workspace', activeWorkspaceId],
    queryFn: () => schedulesApi.listForWorkspace(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
    refetchInterval,
  });

  const workersQuery = useQuery({
    queryKey: ['monitoring', 'workers'],
    queryFn: monitoringApi.workers,
    enabled: isAdmin,
    refetchInterval,
  });

  const healthQuery = useQuery({
    queryKey: ['health', 'ready'],
    queryFn: monitoringApi.healthReady,
    refetchInterval,
  });

  const filteredRuns = useMemo(() => {
    const runs = runsQuery.data ?? [];
    if (range === 'all') return runs;
    const hours = range === '24h' ? 24 : range === '7d' ? 24 * 7 : 24 * 30;
    const cutoff = anchorMs - hours * 3600 * 1000;
    return runs.filter((r) => new Date(r.created_at).getTime() >= cutoff);
  }, [runsQuery.data, range, anchorMs]);

  const workflowNameMap = useMemo(() => {
    const m = new Map<string, string>();
    for (const wf of workflowsQuery.data ?? []) m.set(wf.id, wf.name);
    return m;
  }, [workflowsQuery.data]);

  const avgDurationSeconds = useMemo(() => {
    const completed = filteredRuns.filter((r) => r.started_at && r.finished_at);
    if (completed.length === 0) return null;
    const totalMs = completed.reduce(
      (acc, r) =>
        acc +
        (new Date(r.finished_at!).getTime() -
          new Date(r.started_at!).getTime()),
      0,
    );
    return (totalMs / completed.length / 1000).toFixed(1);
  }, [filteredRuns]);

  const statusDistribution = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const r of filteredRuns) {
      counts[r.state] = (counts[r.state] ?? 0) + 1;
    }
    return Object.entries(counts).map(([name, value]) => ({ name, value }));
  }, [filteredRuns]);

  const runsTimeline = useMemo(() => {
    const byDay = new Map<
      string,
      { day: string; succeeded: number; failed: number; other: number }
    >();
    for (const r of filteredRuns) {
      const day = r.created_at.slice(0, 10);
      const entry = byDay.get(day) ?? {
        day,
        succeeded: 0,
        failed: 0,
        other: 0,
      };
      if (r.state === 'SUCCEEDED') entry.succeeded += 1;
      else if (r.state === 'FAILED') entry.failed += 1;
      else entry.other += 1;
      byDay.set(day, entry);
    }
    return Array.from(byDay.values()).sort((a, b) =>
      a.day.localeCompare(b.day),
    );
  }, [filteredRuns]);

  const recentRuns = filteredRuns.slice(0, 6);
  const recentFailures = filteredRuns
    .filter((r) => r.state === 'FAILED')
    .slice(0, 5);
  const upcomingSchedules = (schedulesQuery.data ?? [])
    .filter((s) => s.enabled && s.next_fire_at)
    .slice(0, 5);

  const tasksSummary = overviewQuery.data?.tasks ?? {};
  const runsByState = wsMonitoringQuery.data?.runs_by_state ?? {};
  const activeWorkers = (workersQuery.data ?? []).filter(
    (w) => w.status === 'ONLINE' || w.status === 'BUSY',
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">
            {activeWorkspace
              ? `${activeWorkspace.name} Overview`
              : 'Workspace Overview'}
          </h1>
          <p className="mt-0.5 text-sm text-[var(--tfx-text-secondary)]">
            Live orchestration metrics, execution health, and recent activity.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <div className="inline-flex rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-0.5 text-xs">
            {(['24h', '7d', '30d', 'all'] as DateRangeKey[]).map((key) => (
              <button
                key={key}
                type="button"
                onClick={() => {
                  setRange(key);
                  setAnchorMs(Date.now());
                }}
                className={`rounded-md px-2.5 py-1 font-medium uppercase ${
                  range === key
                    ? 'bg-indigo-600 text-white'
                    : 'text-[var(--tfx-text-secondary)] hover:text-[var(--tfx-text-primary)]'
                }`}
              >
                {key}
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={() => {
              void runsQuery.refetch();
              void wsMonitoringQuery.refetch();
              void overviewQuery.refetch();
            }}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] px-3 py-1.5 text-xs font-medium hover:border-[var(--tfx-border-strong)]"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
          <Link
            to="/builder"
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-indigo-500"
          >
            <GitBranch className="h-3.5 w-3.5" />
            New DAG
          </Link>
        </div>
      </div>

      {/* Primary KPI Grid */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-4">
          <div className="flex items-center justify-between text-xs text-[var(--tfx-text-secondary)]">
            <span>Active Workflows</span>
            <Play className="h-4 w-4 text-indigo-400" />
          </div>
          <div className="mt-2 text-2xl font-semibold">
            {wsMonitoringQuery.data?.active_workflows ??
              workflowsQuery.data?.length ??
              0}
          </div>
          <div className="mt-1 text-xs text-[var(--tfx-text-muted)]">
            Running now: {runsByState.RUNNING ?? 0}
          </div>
        </div>

        <div className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-4">
          <div className="flex items-center justify-between text-xs text-[var(--tfx-text-secondary)]">
            <span>Success Rate</span>
            <CheckCircle2 className="h-4 w-4 text-green-500" />
          </div>
          <div className="mt-2 text-2xl font-semibold">
            {wsMonitoringQuery.data?.success_rate_percent ?? 0}%
          </div>
          <div className="mt-1 text-xs text-[var(--tfx-text-muted)]">
            {runsByState.SUCCEEDED ?? 0} succeeded / {runsByState.FAILED ?? 0}{' '}
            failed
          </div>
        </div>

        <div className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-4">
          <div className="flex items-center justify-between text-xs text-[var(--tfx-text-secondary)]">
            <span>Tasks (Pending / Running / Done)</span>
            <Activity className="h-4 w-4 text-amber-400" />
          </div>
          <div className="mt-2 text-2xl font-semibold">
            {(tasksSummary.PENDING ?? 0) + (tasksSummary.QUEUED ?? 0)} /{' '}
            {tasksSummary.RUNNING ?? 0} / {tasksSummary.SUCCEEDED ?? 0}
          </div>
          <div className="mt-1 text-xs text-[var(--tfx-text-muted)]">
            Avg run duration:{' '}
            {avgDurationSeconds
              ? `${avgDurationSeconds}s`
              : 'No completed runs'}
          </div>
        </div>

        <div className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-4">
          <div className="flex items-center justify-between text-xs text-[var(--tfx-text-secondary)]">
            <span>{isAdmin ? 'Active Workers' : 'System Health'}</span>
            <Cpu className="h-4 w-4 text-violet-400" />
          </div>
          <div className="mt-2 text-2xl font-semibold">
            {isAdmin
              ? `${activeWorkers.length} / ${workersQuery.data?.length ?? 0}`
              : healthQuery.data?.status === 'ready'
                ? 'Healthy'
                : 'Checking'}
          </div>
          <div className="mt-1 text-xs text-[var(--tfx-text-muted)]">
            API & Brokers: {healthQuery.data?.status ?? 'unknown'}
          </div>
        </div>
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <section className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-5 lg:col-span-2">
          <h2 className="text-sm font-semibold">
            Workflow Executions Over Time
          </h2>
          <p className="text-xs text-[var(--tfx-text-muted)]">
            Grouped by run creation date ({filteredRuns.length} runs in selected
            range)
          </p>
          <div className="mt-4 h-64">
            {runsTimeline.length === 0 ? (
              <div className="flex h-full items-center justify-center text-sm text-[var(--tfx-text-muted)]">
                No runs recorded in this time window.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={runsTimeline}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#27272a" />
                  <XAxis dataKey="day" stroke="#71717a" fontSize={12} />
                  <YAxis stroke="#71717a" fontSize={12} allowDecimals={false} />
                  <Tooltip />
                  <Bar
                    dataKey="succeeded"
                    stackId="a"
                    fill="#22c55e"
                    name="Succeeded"
                  />
                  <Bar
                    dataKey="failed"
                    stackId="a"
                    fill="#ef4444"
                    name="Failed"
                  />
                  <Bar
                    dataKey="other"
                    stackId="a"
                    fill="#6366f1"
                    name="In Progress / Other"
                  />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </section>

        <section className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-5">
          <h2 className="text-sm font-semibold">Run Status Distribution</h2>
          <div className="mt-4 h-64">
            {statusDistribution.length === 0 ? (
              <div className="flex h-full items-center justify-center text-sm text-[var(--tfx-text-muted)]">
                No status data available.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={statusDistribution}
                    dataKey="value"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    innerRadius={48}
                    outerRadius={82}
                  >
                    {statusDistribution.map((entry) => (
                      <Cell
                        key={entry.name}
                        fill={PIE_COLORS[entry.name] ?? '#6366f1'}
                      />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            )}
          </div>
        </section>
      </div>

      {/* Bottom Panels */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <section className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-5">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold">Recent Executions</h2>
            <Link
              to="/executions"
              className="text-xs text-indigo-400 hover:text-indigo-300"
            >
              View all
            </Link>
          </div>
          <div className="mt-3 space-y-2">
            {recentRuns.length === 0 ? (
              <p className="py-4 text-xs text-[var(--tfx-text-muted)]">
                No runs yet.
              </p>
            ) : (
              recentRuns.map((run) => (
                <Link
                  key={run.id}
                  to={`/runs/${run.id}`}
                  className="flex items-center justify-between rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-3 py-2 text-xs hover:border-indigo-500/50"
                >
                  <div className="min-w-0">
                    <div className="truncate font-medium">
                      {workflowNameMap.get(run.workflow_id) ??
                        run.workflow_id.slice(0, 8)}
                    </div>
                    <div className="font-mono text-[11px] text-[var(--tfx-text-muted)]">
                      {run.id.slice(0, 8)} · {run.trigger_type}
                    </div>
                  </div>
                  <StatusBadge status={run.state} />
                </Link>
              ))
            )}
          </div>
        </section>

        <section className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-5">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold">Upcoming Schedules</h2>
            <Link
              to="/schedules"
              className="text-xs text-indigo-400 hover:text-indigo-300"
            >
              Manage
            </Link>
          </div>
          <div className="mt-3 space-y-2">
            {upcomingSchedules.length === 0 ? (
              <p className="py-4 text-xs text-[var(--tfx-text-muted)]">
                No enabled schedules.
              </p>
            ) : (
              upcomingSchedules.map((s) => (
                <div
                  key={s.id}
                  className="flex items-center justify-between rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-3 py-2 text-xs"
                >
                  <div className="min-w-0">
                    <div className="truncate font-medium">
                      {workflowNameMap.get(s.workflow_id) ??
                        s.workflow_id.slice(0, 8)}
                    </div>
                    <div className="font-mono text-[11px] text-[var(--tfx-text-muted)]">
                      {s.cron_expression} ({s.timezone})
                    </div>
                  </div>
                  <span className="inline-flex items-center gap-1 text-[11px] text-indigo-400">
                    <CalendarClock className="h-3 w-3" />
                    {s.next_fire_at
                      ? new Date(s.next_fire_at).toLocaleTimeString()
                      : '—'}
                  </span>
                </div>
              ))
            )}
          </div>
        </section>

        <section className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-5">
          <h2 className="text-sm font-semibold">Recent Failures</h2>
          <div className="mt-3 space-y-2">
            {recentFailures.length === 0 ? (
              <p className="py-4 text-xs text-[var(--tfx-text-muted)]">
                No failed runs in the selected range.
              </p>
            ) : (
              recentFailures.map((run) => (
                <Link
                  key={run.id}
                  to={`/runs/${run.id}`}
                  className="flex items-center justify-between rounded-lg border border-red-500/30 bg-red-500/5 px-3 py-2 text-xs hover:border-red-500/60"
                >
                  <div className="flex min-w-0 items-center gap-2">
                    <XCircle className="h-3.5 w-3.5 shrink-0 text-red-500" />
                    <span className="truncate font-medium">
                      {workflowNameMap.get(run.workflow_id) ??
                        run.id.slice(0, 8)}
                    </span>
                  </div>
                  <span className="text-[11px] text-[var(--tfx-text-muted)]">
                    {new Date(run.created_at).toLocaleDateString()}
                  </span>
                </Link>
              ))
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
