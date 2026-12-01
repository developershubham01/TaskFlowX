import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { monitoringApi } from '../api/endpoints';
import { useActiveWorkspace } from '../hooks/useWorkspace';

type RangeKey = '24h' | '7d' | '30d' | '90d' | 'all';
type GranularityKey = 'hour' | 'day';

export default function AnalyticsPage() {
  const { activeWorkspaceId } = useActiveWorkspace();
  const [range, setRange] = useState<RangeKey>('7d');
  const [granularity, setGranularity] = useState<GranularityKey>('day');

  const analyticsQuery = useQuery({
    queryKey: [
      'monitoring',
      'analytics',
      activeWorkspaceId,
      range,
      granularity,
    ],
    queryFn: () =>
      monitoringApi.analytics(activeWorkspaceId!, { range, granularity }),
    enabled: Boolean(activeWorkspaceId),
  });

  const data = analyticsQuery.data;

  const bucketPoints = useMemo(() => {
    return (data?.buckets ?? []).map((b) => ({
      bucket:
        granularity === 'hour'
          ? new Date(b.bucket).toLocaleString(undefined, {
              month: 'short',
              day: 'numeric',
              hour: '2-digit',
            })
          : new Date(b.bucket).toLocaleDateString(undefined, {
              month: 'short',
              day: 'numeric',
            }),
      succeeded: b.succeeded,
      failed: b.failed,
      cancelled: b.cancelled,
      total: b.total,
    }));
  }, [data?.buckets, granularity]);

  const triggerCounts = useMemo(() => {
    const tc = data?.trigger_counts ?? {};
    return Object.entries(tc).map(([trigger, count]) => ({ trigger, count }));
  }, [data?.trigger_counts]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">
            Workflow Analytics
          </h1>
          <p className="mt-0.5 text-sm text-[var(--tfx-text-secondary)]">
            Server-side historical aggregation across all workspace runs (
            {data?.total_runs ?? 0} runs in range).
          </p>
        </div>

        <div className="flex items-center gap-2">
          <select
            aria-label="Analytics date range"
            value={range}
            onChange={(e) => setRange(e.target.value as RangeKey)}
            className="rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] px-3 py-1.5 text-xs"
          >
            <option value="24h">Last 24 hours</option>
            <option value="7d">Last 7 days</option>
            <option value="30d">Last 30 days</option>
            <option value="90d">Last 90 days</option>
            <option value="all">All time</option>
          </select>
          <select
            aria-label="Analytics granularity"
            value={granularity}
            onChange={(e) => setGranularity(e.target.value as GranularityKey)}
            className="rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] px-3 py-1.5 text-xs"
          >
            <option value="hour">Hourly</option>
            <option value="day">Daily</option>
          </select>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-4">
          <div className="text-xs text-[var(--tfx-text-muted)]">
            Workspace Success Rate
          </div>
          <div className="mt-1 text-2xl font-semibold text-green-400">
            {data?.success_rate_percent ?? 0}%
          </div>
          <div className="mt-1 text-xs text-[var(--tfx-text-secondary)]">
            {data?.succeeded ?? 0} succeeded / {data?.failed ?? 0} failed
          </div>
        </div>
        <div className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-4">
          <div className="text-xs text-[var(--tfx-text-muted)]">
            Total Recorded Runs
          </div>
          <div className="mt-1 text-2xl font-semibold">
            {data?.total_runs ?? 0}
          </div>
          <div className="mt-1 text-xs text-[var(--tfx-text-secondary)]">
            {data?.total_tasks ?? 0} tasks ({data?.succeeded_tasks ?? 0}{' '}
            succeeded)
          </div>
        </div>
        <div className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-4">
          <div className="text-xs text-[var(--tfx-text-muted)]">
            Duration (Avg / p50 / p95)
          </div>
          <div className="mt-1 text-lg font-semibold">
            {data?.avg_duration_seconds != null
              ? `${data.avg_duration_seconds}s`
              : '—'}{' '}
            <span className="text-xs font-normal text-[var(--tfx-text-muted)]">
              / {data?.p50_duration_seconds ?? '—'}s /{' '}
              {data?.p95_duration_seconds ?? '—'}s
            </span>
          </div>
        </div>
        <div className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-4">
          <div className="text-xs text-[var(--tfx-text-muted)]">
            Total Task Retries
          </div>
          <div className="mt-1 text-2xl font-semibold text-amber-400">
            {data?.total_retries ?? 0}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-5">
          <h2 className="text-sm font-semibold">
            Workflow Executions Over Time ({granularity})
          </h2>
          <div className="mt-4 h-64">
            {bucketPoints.length === 0 ? (
              <div className="flex h-full items-center justify-center text-xs text-[var(--tfx-text-muted)]">
                No workflow runs in the selected date range.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={bucketPoints}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#27272a" />
                  <XAxis dataKey="bucket" stroke="#71717a" fontSize={11} />
                  <YAxis stroke="#71717a" fontSize={12} allowDecimals={false} />
                  <Tooltip />
                  <Line
                    type="monotone"
                    dataKey="succeeded"
                    stroke="#22c55e"
                    strokeWidth={2}
                    name="Succeeded"
                  />
                  <Line
                    type="monotone"
                    dataKey="failed"
                    stroke="#ef4444"
                    strokeWidth={2}
                    name="Failed"
                  />
                  <Line
                    type="monotone"
                    dataKey="total"
                    stroke="#6366f1"
                    strokeWidth={2}
                    name="Total"
                  />
                </LineChart>
              </ResponsiveContainer>
            )}
          </div>
        </section>

        <section className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-5">
          <h2 className="text-sm font-semibold">Runs by Trigger Type</h2>
          <div className="mt-4 h-64">
            {triggerCounts.length === 0 ? (
              <div className="flex h-full items-center justify-center text-xs text-[var(--tfx-text-muted)]">
                No trigger breakdown available for this range.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={triggerCounts}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#27272a" />
                  <XAxis dataKey="trigger" stroke="#71717a" fontSize={12} />
                  <YAxis stroke="#71717a" fontSize={12} allowDecimals={false} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#8b5cf6" name="Runs" />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
