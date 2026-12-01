import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ShieldCheck } from 'lucide-react';
import { workspacesApi } from '../api/endpoints';
import { useActiveWorkspace } from '../hooks/useWorkspace';

export default function AuditLogsPage() {
  const { activeWorkspaceId, can } = useActiveWorkspace();
  const [actionFilter, setActionFilter] = useState('');
  const [page, setPage] = useState(0);
  const pageSize = 25;

  const canAudit = can('audit:read');

  const auditQuery = useQuery({
    queryKey: ['audit-logs', activeWorkspaceId, actionFilter, page],
    queryFn: () =>
      workspacesApi.listAuditLogs(activeWorkspaceId!, {
        action: actionFilter.trim() || undefined,
        limit: pageSize,
        offset: page * pageSize,
      }),
    enabled: Boolean(activeWorkspaceId) && canAudit,
  });

  if (!canAudit) {
    return (
      <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-6 text-sm text-amber-400">
        Audit logs require `audit:read` permission (Admin or Owner role).
      </div>
    );
  }

  const logs = auditQuery.data ?? [];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-2.5">
          <ShieldCheck className="h-6 w-6 text-indigo-400" />
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">
              Audit Logs
            </h1>
            <p className="text-sm text-[var(--tfx-text-secondary)]">
              Security and governance trail for the active workspace.
            </p>
          </div>
        </div>
        <input
          type="search"
          value={actionFilter}
          onChange={(e) => {
            setActionFilter(e.target.value);
            setPage(0);
          }}
          placeholder="Filter by action..."
          aria-label="Filter audit actions"
          className="rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] px-3 py-1.5 text-sm"
        />
      </div>

      <div className="overflow-x-auto rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)]">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-[var(--tfx-border-subtle)] text-xs text-[var(--tfx-text-muted)]">
            <tr>
              <th className="px-4 py-3">Timestamp</th>
              <th className="px-4 py-3">Action</th>
              <th className="px-4 py-3">Resource</th>
              <th className="px-4 py-3">Details</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--tfx-border-subtle)]">
            {logs.length === 0 ? (
              <tr>
                <td
                  colSpan={4}
                  className="px-4 py-8 text-center text-xs text-[var(--tfx-text-muted)]"
                >
                  No audit entries found.
                </td>
              </tr>
            ) : (
              logs.map((entry) => (
                <tr key={entry.id}>
                  <td className="px-4 py-3 text-xs text-[var(--tfx-text-muted)]">
                    {new Date(entry.created_at).toLocaleString()}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-indigo-400">
                    {entry.action}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs">
                    {entry.resource_type}{' '}
                    {entry.resource_id
                      ? `(${entry.resource_id.slice(0, 8)})`
                      : ''}
                  </td>
                  <td className="px-4 py-3 font-mono text-[11px] text-[var(--tfx-text-secondary)]">
                    {JSON.stringify(entry.details)}
                  </td>
                </tr>
              ))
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
            disabled={logs.length < pageSize}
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
