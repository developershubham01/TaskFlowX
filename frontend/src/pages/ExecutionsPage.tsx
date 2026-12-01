import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { ArrowUpDown, Download, ExternalLink, Search } from 'lucide-react';
import { runsApi, workflowsApi } from '../api/endpoints';
import { StatusBadge } from '../components/StatusBadge';
import { useActiveWorkspace } from '../hooks/useWorkspace';
import type { WorkflowRunState } from '../types/api';

export default function ExecutionsPage() {
  const { activeWorkspaceId } = useActiveWorkspace();
  const [stateFilter, setStateFilter] = useState<WorkflowRunState | ''>('');
  const [workflowFilter, setWorkflowFilter] = useState('');
  const [triggerFilter, setTriggerFilter] = useState('');
  const [search, setSearch] = useState('');
  const [sortDesc, setSortDesc] = useState(true);
  const [page, setPage] = useState(0);
  const pageSize = 25;

  const workflowsQuery = useQuery({
    queryKey: ['workflows', activeWorkspaceId],
    queryFn: () => workflowsApi.list(activeWorkspaceId!, { limit: 200 }),
    enabled: Boolean(activeWorkspaceId),
  });

  const runsQuery = useQuery({
    queryKey: [
      'runs',
      'history',
      activeWorkspaceId,
      stateFilter,
      workflowFilter,
      triggerFilter,
      page,
    ],
    queryFn: () =>
      runsApi.listForWorkspace(activeWorkspaceId!, {
        state: stateFilter || undefined,
        workflow_id: workflowFilter || undefined,
        trigger_type: triggerFilter || undefined,
        limit: pageSize,
        offset: page * pageSize,
      }),
    enabled: Boolean(activeWorkspaceId),
  });

  const wfMap = useMemo(() => {
    const m = new Map<string, string>();
    for (const w of workflowsQuery.data ?? []) m.set(w.id, w.name);
    return m;
  }, [workflowsQuery.data]);

  const rows = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = (runsQuery.data ?? []).filter((r) => {
      if (!q) return true;
      const wfName = (wfMap.get(r.workflow_id) ?? '').toLowerCase();
      return r.id.toLowerCase().includes(q) || wfName.includes(q);
    });
    if (!sortDesc) return [...list].reverse();
    return list;
  }, [runsQuery.data, search, wfMap, sortDesc]);

  const exportCsv = () => {
    const header =
      'run_id,workflow_name,state,trigger_type,created_at,started_at,finished_at\n';
    const body = rows
      .map((r) =>
        [
          r.id,
          `"${(wfMap.get(r.workflow_id) ?? r.workflow_id).replace(/"/g, '""')}"`,
          r.state,
          r.trigger_type,
          r.created_at,
          r.started_at ?? '',
          r.finished_at ?? '',
        ].join(','),
      )
      .join('\n');
    const blob = new Blob([header + body], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `taskflowx-runs-page-${page + 1}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">
            Execution History
          </h1>
          <p className="mt-0.5 text-sm text-[var(--tfx-text-secondary)]">
            Server-paginated workflow runs across your active workspace.
          </p>
        </div>
        <button
          type="button"
          disabled={rows.length === 0}
          onClick={exportCsv}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] px-3 py-1.5 text-xs font-medium disabled:opacity-40"
        >
          <Download className="h-3.5 w-3.5" />
          Export CSV ({rows.length})
        </button>
      </div>

      <div className="flex flex-wrap items-center gap-2.5 rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-3">
        <div className="relative min-w-[200px] flex-1 sm:max-w-xs">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--tfx-text-muted)]" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter by run ID or workflow..."
            aria-label="Search executions"
            className="w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] py-1.5 pl-9 pr-3 text-sm"
          />
        </div>

        <select
          aria-label="Filter by state"
          value={stateFilter}
          onChange={(e) => {
            setStateFilter(e.target.value as WorkflowRunState | '');
            setPage(0);
          }}
          className="rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-3 py-1.5 text-sm"
        >
          <option value="">All States</option>
          <option value="PENDING">PENDING</option>
          <option value="QUEUED">QUEUED</option>
          <option value="RUNNING">RUNNING</option>
          <option value="SUCCEEDED">SUCCEEDED</option>
          <option value="FAILED">FAILED</option>
          <option value="CANCELLED">CANCELLED</option>
        </select>

        <select
          aria-label="Filter by workflow"
          value={workflowFilter}
          onChange={(e) => {
            setWorkflowFilter(e.target.value);
            setPage(0);
          }}
          className="rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-3 py-1.5 text-sm"
        >
          <option value="">All Workflows</option>
          {(workflowsQuery.data ?? []).map((w) => (
            <option key={w.id} value={w.id}>
              {w.name}
            </option>
          ))}
        </select>

        <select
          aria-label="Filter by trigger"
          value={triggerFilter}
          onChange={(e) => {
            setTriggerFilter(e.target.value);
            setPage(0);
          }}
          className="rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-3 py-1.5 text-sm"
        >
          <option value="">All Triggers</option>
          <option value="MANUAL">MANUAL</option>
          <option value="SCHEDULED">SCHEDULED</option>
          <option value="API">API</option>
        </select>
      </div>

      <div className="overflow-x-auto rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)]">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-[var(--tfx-border-subtle)] text-xs text-[var(--tfx-text-muted)]">
            <tr>
              <th className="px-4 py-3">Run ID</th>
              <th className="px-4 py-3">Workflow</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Trigger</th>
              <th className="px-4 py-3">Duration</th>
              <th className="px-4 py-3">
                <button
                  type="button"
                  onClick={() => setSortDesc((v) => !v)}
                  className="inline-flex items-center gap-1 hover:text-[var(--tfx-text-primary)]"
                >
                  Created <ArrowUpDown className="h-3 w-3" />
                </button>
              </th>
              <th className="px-4 py-3 text-right">Inspect</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--tfx-border-subtle)]">
            {runsQuery.isLoading ? (
              <tr>
                <td
                  colSpan={7}
                  className="px-4 py-8 text-center text-xs text-[var(--tfx-text-muted)]"
                >
                  Loading executions...
                </td>
              </tr>
            ) : rows.length === 0 ? (
              <tr>
                <td
                  colSpan={7}
                  className="px-4 py-8 text-center text-xs text-[var(--tfx-text-muted)]"
                >
                  No matching workflow runs found.
                </td>
              </tr>
            ) : (
              rows.map((r) => {
                const dur =
                  r.started_at && r.finished_at
                    ? `${((new Date(r.finished_at).getTime() - new Date(r.started_at).getTime()) / 1000).toFixed(2)}s`
                    : r.started_at
                      ? 'Running'
                      : '—';
                return (
                  <tr
                    key={r.id}
                    className="hover:bg-[var(--tfx-bg-elevated)]/40"
                  >
                    <td className="px-4 py-3 font-mono text-xs">
                      {r.id.slice(0, 8)}
                    </td>
                    <td className="px-4 py-3 font-medium">
                      {wfMap.get(r.workflow_id) ?? r.workflow_id.slice(0, 8)}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={r.state} />
                    </td>
                    <td className="px-4 py-3 text-xs text-[var(--tfx-text-secondary)]">
                      {r.trigger_type}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs">{dur}</td>
                    <td className="px-4 py-3 text-xs text-[var(--tfx-text-muted)]">
                      {new Date(r.created_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Link
                        to={`/runs/${r.id}`}
                        className="inline-flex items-center gap-1 text-xs font-medium text-indigo-400 hover:text-indigo-300"
                      >
                        Details <ExternalLink className="h-3 w-3" />
                      </Link>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      <div className="flex items-center justify-between text-xs text-[var(--tfx-text-secondary)]">
        <span>Page {page + 1}</span>
        <div className="flex gap-2">
          <button
            type="button"
            disabled={page === 0}
            onClick={() => setPage((p) => Math.max(0, p - 1))}
            className="rounded-lg border border-[var(--tfx-border-subtle)] px-3 py-1.5 disabled:opacity-40"
          >
            Previous
          </button>
          <button
            type="button"
            disabled={(runsQuery.data?.length ?? 0) < pageSize}
            onClick={() => setPage((p) => p + 1)}
            className="rounded-lg border border-[var(--tfx-border-subtle)] px-3 py-1.5 disabled:opacity-40"
          >
            Next
          </button>
        </div>
      </div>
    </div>
  );
}
