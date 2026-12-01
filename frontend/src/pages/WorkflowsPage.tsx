import { useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Archive,
  CheckCircle2,
  Edit3,
  GitBranch,
  History,
  LayoutGrid,
  List,
  Play,
  Plus,
  Search,
  UploadCloud,
} from 'lucide-react';
import { runsApi, workflowsApi } from '../api/endpoints';
import { ApiError } from '../api/client';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { useToastStore } from '../components/ToastProvider';
import { useActiveWorkspace } from '../hooks/useWorkspace';
import type { WorkflowRead } from '../types/api';

export default function WorkflowsPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const pushToast = useToastStore((s) => s.push);
  const { activeWorkspaceId, can } = useActiveWorkspace();

  const [viewMode, setViewMode] = useState<'cards' | 'table'>('cards');
  const [search, setSearch] = useState('');
  const [activeFilter, setActiveFilter] = useState<
    'active' | 'archived' | 'all'
  >('active');
  const [sortBy, setSortBy] = useState<'created_at' | 'updated_at' | 'name'>(
    'updated_at',
  );
  const [page, setPage] = useState(0);
  const pageSize = 12;

  const [archiveTarget, setArchiveTarget] = useState<WorkflowRead | null>(null);
  const [versionsTarget, setVersionsTarget] = useState<WorkflowRead | null>(
    null,
  );

  const workflowsQuery = useQuery({
    queryKey: [
      'workflows',
      activeWorkspaceId,
      activeFilter,
      sortBy,
      search,
      page,
    ],
    queryFn: () =>
      workflowsApi.list(activeWorkspaceId!, {
        is_active:
          activeFilter === 'all' ? undefined : activeFilter === 'active',
        search: search.trim() || undefined,
        sort_by: sortBy,
        limit: pageSize,
        offset: page * pageSize,
      }),
    enabled: Boolean(activeWorkspaceId),
  });

  const versionsQuery = useQuery({
    queryKey: ['workflow-versions', versionsTarget?.id],
    queryFn: () => workflowsApi.listVersions(versionsTarget!.id),
    enabled: Boolean(versionsTarget),
  });

  const runMutation = useMutation({
    mutationFn: (wf: WorkflowRead) =>
      runsApi.create(
        wf.id,
        { trigger_payload: { source: 'ui' } },
        `ui-${wf.id}-${crypto.randomUUID()}`,
      ),
    onSuccess: (run) => {
      void queryClient.invalidateQueries({ queryKey: ['runs'] });
      pushToast({
        variant: 'success',
        title: 'Workflow execution queued',
        description: `Run ${run.id.slice(0, 8)} created`,
      });
      navigate(`/runs/${run.id}`);
    },
    onError: (err) => {
      pushToast({
        variant: 'error',
        title: 'Execution failed to start',
        description:
          err instanceof ApiError
            ? err.message
            : 'Ensure workflow has a published version.',
      });
    },
  });

  const publishMutation = useMutation({
    mutationFn: (wf: WorkflowRead) =>
      workflowsApi.publish(wf.id, wf.lock_version),
    onSuccess: (ver) => {
      void queryClient.invalidateQueries({ queryKey: ['workflows'] });
      void queryClient.invalidateQueries({ queryKey: ['workflow-versions'] });
      pushToast({
        variant: 'success',
        title: `Published v${ver.version_number}`,
        description: `Checksum ${ver.dag_checksum.slice(0, 12)}`,
      });
    },
    onError: (err) => {
      pushToast({
        variant: 'error',
        title:
          err instanceof ApiError && err.status === 409
            ? 'Version conflict (409)'
            : 'Publish failed',
        description: err instanceof ApiError ? err.message : 'Unexpected error',
      });
    },
  });

  const archiveMutation = useMutation({
    mutationFn: (wf: WorkflowRead) => workflowsApi.archive(wf.id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['workflows'] });
      setArchiveTarget(null);
      pushToast({ variant: 'success', title: 'Workflow archived' });
    },
    onError: (err) => {
      pushToast({
        variant: 'error',
        title: 'Archive failed',
        description: err instanceof ApiError ? err.message : 'Unexpected error',
      });
    },
  });

  const workflows = useMemo(
    () => workflowsQuery.data ?? [],
    [workflowsQuery.data],
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Workflows</h1>
          <p className="mt-0.5 text-sm text-[var(--tfx-text-secondary)]">
            Manage DAG definitions, immutable versions, and manual runs.
          </p>
        </div>
        {can('workflows:write') ? (
          <Link
            to="/builder"
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500"
          >
            <Plus className="h-4 w-4" />
            Create Workflow
          </Link>
        ) : null}
      </div>

      {/* Filters & Controls */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-3">
        <div className="flex flex-1 flex-wrap items-center gap-2.5">
          <div className="relative min-w-[200px] flex-1 sm:max-w-xs">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--tfx-text-muted)]" />
            <input
              type="search"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(0);
              }}
              placeholder="Search workflows..."
              aria-label="Search workflows"
              className="w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] py-1.5 pl-9 pr-3 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <select
            aria-label="Filter workflow status"
            value={activeFilter}
            onChange={(e) => {
              setActiveFilter(e.target.value as 'active' | 'archived' | 'all');
              setPage(0);
            }}
            className="rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-3 py-1.5 text-sm"
          >
            <option value="active">Active</option>
            <option value="archived">Archived</option>
            <option value="all">All</option>
          </select>

          <select
            aria-label="Sort workflows"
            value={sortBy}
            onChange={(e) =>
              setSortBy(e.target.value as 'created_at' | 'updated_at' | 'name')
            }
            className="rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-3 py-1.5 text-sm"
          >
            <option value="updated_at">Recently updated</option>
            <option value="created_at">Recently created</option>
            <option value="name">Name (A–Z)</option>
          </select>
        </div>

        <div className="inline-flex rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] p-0.5">
          <button
            type="button"
            onClick={() => setViewMode('cards')}
            className={`rounded-md p-1.5 ${viewMode === 'cards' ? 'bg-indigo-600 text-white' : 'text-[var(--tfx-text-muted)]'}`}
            aria-label="Card view"
          >
            <LayoutGrid className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={() => setViewMode('table')}
            className={`rounded-md p-1.5 ${viewMode === 'table' ? 'bg-indigo-600 text-white' : 'text-[var(--tfx-text-muted)]'}`}
            aria-label="Table view"
          >
            <List className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Content */}
      {workflowsQuery.isLoading ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
          {[1, 2, 3].map((i) => (
            <div
              key={i}
              className="h-44 animate-pulse rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)]"
            />
          ))}
        </div>
      ) : workflows.length === 0 ? (
        <div className="rounded-xl border border-dashed border-[var(--tfx-border-strong)] bg-[var(--tfx-bg-surface)] p-12 text-center">
          <GitBranch className="mx-auto h-8 w-8 text-[var(--tfx-text-muted)]" />
          <h2 className="mt-3 text-base font-medium">No workflows found</h2>
          <p className="mt-1 text-sm text-[var(--tfx-text-secondary)]">
            Create a visual DAG pipeline in the Workflow Builder to get started.
          </p>
        </div>
      ) : viewMode === 'cards' ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
          {workflows.map((wf) => (
            <article
              key={wf.id}
              className="flex flex-col justify-between rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-5 transition hover:border-indigo-500/40"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <h2 className="text-base font-semibold text-[var(--tfx-text-primary)]">
                    {wf.name}
                  </h2>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                      wf.is_active
                        ? 'bg-green-500/15 text-green-400'
                        : 'bg-zinc-500/15 text-zinc-400'
                    }`}
                  >
                    {wf.is_active ? 'Active' : 'Archived'}
                  </span>
                </div>
                <p className="mt-1 line-clamp-2 text-xs text-[var(--tfx-text-secondary)]">
                  {wf.description || 'No description'}
                </p>
                <div className="mt-3 flex flex-wrap gap-3 text-xs text-[var(--tfx-text-muted)]">
                  <span>{wf.draft_definition?.nodes?.length ?? 0} nodes</span>
                  <span>{wf.draft_definition?.edges?.length ?? 0} edges</span>
                  <span>rev #{wf.lock_version}</span>
                </div>
              </div>

              <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-[var(--tfx-border-subtle)] pt-3">
                {can('runs:create') && wf.is_active ? (
                  <button
                    type="button"
                    disabled={runMutation.isPending}
                    onClick={() => runMutation.mutate(wf)}
                    className="inline-flex items-center gap-1 rounded-md bg-indigo-600 px-2.5 py-1.5 text-xs font-medium text-white hover:bg-indigo-500"
                  >
                    <Play className="h-3 w-3" />
                    Run
                  </button>
                ) : null}
                <Link
                  to={`/builder/${wf.id}`}
                  className="inline-flex items-center gap-1 rounded-md border border-[var(--tfx-border-subtle)] px-2.5 py-1.5 text-xs font-medium hover:bg-[var(--tfx-bg-elevated)]"
                >
                  <Edit3 className="h-3 w-3" />
                  {can('workflows:write') ? 'Edit DAG' : 'View DAG'}
                </Link>
                {can('workflows:publish') && wf.is_active ? (
                  <button
                    type="button"
                    onClick={() => publishMutation.mutate(wf)}
                    className="inline-flex items-center gap-1 rounded-md border border-[var(--tfx-border-subtle)] px-2.5 py-1.5 text-xs font-medium hover:bg-[var(--tfx-bg-elevated)]"
                  >
                    <UploadCloud className="h-3 w-3" />
                    Publish
                  </button>
                ) : null}
                <button
                  type="button"
                  onClick={() => setVersionsTarget(wf)}
                  className="inline-flex items-center gap-1 rounded-md border border-[var(--tfx-border-subtle)] px-2.5 py-1.5 text-xs font-medium hover:bg-[var(--tfx-bg-elevated)]"
                >
                  <History className="h-3 w-3" />
                  Versions
                </button>
                {can('workflows:delete') && wf.is_active ? (
                  <button
                    type="button"
                    onClick={() => setArchiveTarget(wf)}
                    className="ml-auto rounded-md p-1.5 text-[var(--tfx-text-muted)] hover:bg-red-500/10 hover:text-red-400"
                    aria-label={`Archive ${wf.name}`}
                  >
                    <Archive className="h-3.5 w-3.5" />
                  </button>
                ) : null}
              </div>
            </article>
          ))}
        </div>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)]">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-[var(--tfx-border-subtle)] text-xs text-[var(--tfx-text-muted)]">
              <tr>
                <th className="px-4 py-3">Name</th>
                <th className="px-4 py-3">Nodes / Edges</th>
                <th className="px-4 py-3">Revision</th>
                <th className="px-4 py-3">Updated</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--tfx-border-subtle)]">
              {workflows.map((wf) => (
                <tr
                  key={wf.id}
                  className="hover:bg-[var(--tfx-bg-elevated)]/40"
                >
                  <td className="px-4 py-3 font-medium">{wf.name}</td>
                  <td className="px-4 py-3 text-xs text-[var(--tfx-text-secondary)]">
                    {wf.draft_definition?.nodes?.length ?? 0} /{' '}
                    {wf.draft_definition?.edges?.length ?? 0}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs">
                    #{wf.lock_version}
                  </td>
                  <td className="px-4 py-3 text-xs text-[var(--tfx-text-muted)]">
                    {new Date(wf.updated_at).toLocaleString()}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <div className="inline-flex items-center gap-2">
                      {can('runs:create') && wf.is_active ? (
                        <button
                          type="button"
                          onClick={() => runMutation.mutate(wf)}
                          className="rounded bg-indigo-600 px-2.5 py-1 text-xs font-medium text-white"
                        >
                          Run
                        </button>
                      ) : null}
                      <Link
                        to={`/builder/${wf.id}`}
                        className="rounded border border-[var(--tfx-border-subtle)] px-2.5 py-1 text-xs"
                      >
                        Builder
                      </Link>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Pagination */}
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
            disabled={workflows.length < pageSize}
            onClick={() => setPage((p) => p + 1)}
            className="rounded-lg border border-[var(--tfx-border-subtle)] px-3 py-1.5 disabled:opacity-40"
          >
            Next
          </button>
        </div>
      </div>

      {/* Version History Modal */}
      {versionsTarget ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-lg rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-6 shadow-xl">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold">
                Versions — {versionsTarget.name}
              </h2>
              <button
                type="button"
                onClick={() => setVersionsTarget(null)}
                className="text-xs text-[var(--tfx-text-muted)] hover:text-[var(--tfx-text-primary)]"
              >
                Close
              </button>
            </div>
            <div className="mt-4 max-h-80 space-y-2 overflow-y-auto">
              {versionsQuery.isLoading ? (
                <p className="text-sm text-[var(--tfx-text-muted)]">
                  Loading versions...
                </p>
              ) : (versionsQuery.data ?? []).length === 0 ? (
                <p className="text-sm text-[var(--tfx-text-muted)]">
                  No published versions yet. Publish the workflow first.
                </p>
              ) : (
                (versionsQuery.data ?? []).map((v) => (
                  <div
                    key={v.id}
                    className="flex items-center justify-between rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] p-3 text-xs"
                  >
                    <div>
                      <div className="flex items-center gap-2 font-semibold">
                        <span>Version {v.version_number}</span>
                        {v.is_published ? (
                          <span className="inline-flex items-center gap-1 text-green-400">
                            <CheckCircle2 className="h-3 w-3" /> Published
                          </span>
                        ) : null}
                      </div>
                      <div className="mt-0.5 font-mono text-[11px] text-[var(--tfx-text-muted)]">
                        {v.dag_checksum.slice(0, 16)} ·{' '}
                        {v.task_definitions.length} tasks
                      </div>
                    </div>
                    <Link
                      to={`/builder/${versionsTarget.id}?version=${v.id}`}
                      onClick={() => setVersionsTarget(null)}
                      className="rounded border border-[var(--tfx-border-subtle)] px-2.5 py-1 hover:bg-[var(--tfx-bg-elevated)]"
                    >
                      Inspect
                    </Link>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      ) : null}

      <ConfirmDialog
        open={Boolean(archiveTarget)}
        destructive
        title="Archive workflow?"
        description={`"${archiveTarget?.name ?? ''}" will be marked inactive and hidden from active workflows.`}
        confirmLabel="Archive"
        loading={archiveMutation.isPending}
        onCancel={() => setArchiveTarget(null)}
        onConfirm={() => archiveTarget && archiveMutation.mutate(archiveTarget)}
      />
    </div>
  );
}
