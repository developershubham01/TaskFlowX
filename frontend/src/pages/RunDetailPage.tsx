import { useCallback, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Background,
  Controls,
  ReactFlow,
  type Edge,
  type Node,
} from '@xyflow/react';
import { Ban, Clock, GitBranch, ScrollText } from 'lucide-react';
import { runsApi, workflowsApi } from '../api/endpoints';
import { ApiError } from '../api/client';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { DagNodeCard, type DagNodeData } from '../components/DagNodeCard';
import { ExecutionTimeline } from '../components/ExecutionTimeline';
import { LiveLogViewer } from '../components/LiveLogViewer';
import { StatusBadge } from '../components/StatusBadge';
import { useToastStore } from '../components/ToastProvider';
import { useWebSocketStream } from '../hooks/useWebSocketStream';
import { useActiveWorkspace } from '../hooks/useWorkspace';
import { autoLayoutDag } from '../lib/dag';
import type {
  TaskExecutionLogRead,
  TaskRunState,
  WsLifecycleFrame,
} from '../types/api';

const NODE_TYPES = { dagNode: DagNodeCard };
const TERMINAL_RUN_STATES = new Set(['SUCCEEDED', 'FAILED', 'CANCELLED']);

export default function RunDetailPage() {
  const { runId } = useParams<{ runId: string }>();
  const queryClient = useQueryClient();
  const pushToast = useToastStore((s) => s.push);
  const { can } = useActiveWorkspace();

  const [activeTab, setActiveTab] = useState<'dag' | 'timeline' | 'logs'>(
    'dag',
  );
  const [selectedTaskKey, setSelectedTaskKey] = useState<string | null>(null);
  const [confirmCancel, setConfirmCancel] = useState(false);
  const [logsPaused, setLogsPaused] = useState(false);
  const [logsCleared, setLogsCleared] = useState(false);
  const [streamedLogs, setStreamedLogs] = useState<TaskExecutionLogRead[]>([]);

  const snapshotQuery = useQuery({
    queryKey: ['run-snapshot', runId],
    queryFn: () => runsApi.getSnapshot(runId!),
    enabled: Boolean(runId),
    refetchInterval: (q) =>
      q.state.data && TERMINAL_RUN_STATES.has(q.state.data.run.state)
        ? false
        : 4000,
  });

  const run = snapshotQuery.data?.run;
  const tasks = useMemo(
    () => snapshotQuery.data?.task_runs ?? [],
    [snapshotQuery.data?.task_runs],
  );
  const isTerminal = run ? TERMINAL_RUN_STATES.has(run.state) : false;

  const workflowQuery = useQuery({
    queryKey: ['workflow', run?.workflow_id],
    queryFn: () => workflowsApi.get(run!.workflow_id),
    enabled: Boolean(run?.workflow_id),
  });

  const versionQuery = useQuery({
    queryKey: ['workflow-version', run?.workflow_id, run?.workflow_version_id],
    queryFn: () =>
      workflowsApi.getVersion(run!.workflow_id, run!.workflow_version_id),
    enabled: Boolean(run?.workflow_id && run?.workflow_version_id),
  });

  const attemptsQuery = useQuery({
    queryKey: ['run-attempts', runId],
    queryFn: () => runsApi.listAttempts(runId!),
    enabled: Boolean(runId),
    refetchInterval: isTerminal ? false : 4000,
  });

  const logsQuery = useQuery({
    queryKey: ['run-logs', runId],
    queryFn: () => runsApi.listLogs(runId!, { limit: 500 }),
    enabled: Boolean(runId),
  });

  const liveLogs = useMemo(() => {
    if (logsCleared) return streamedLogs;
    const base = logsQuery.data ?? [];
    const seen = new Set(base.map((l) => l.id));
    return [...base, ...streamedLogs.filter((l) => !seen.has(l.id))];
  }, [logsCleared, logsQuery.data, streamedLogs]);

  const handleRunEvent = useCallback(() => {
    void queryClient.invalidateQueries({ queryKey: ['run-snapshot', runId] });
    void queryClient.invalidateQueries({ queryKey: ['run-attempts', runId] });
  }, [queryClient, runId]);

  const handleLogEvent = useCallback(
    (frame: WsLifecycleFrame) => {
      if (logsPaused || frame.event_type !== 'task.log') return;
      const msg =
        typeof frame.payload?.message === 'string' ? frame.payload.message : '';
      const level =
        typeof frame.payload?.level === 'string' ? frame.payload.level : 'INFO';
      const entry: TaskExecutionLogRead = {
        id: frame.id ?? `ws-${frame.sequence ?? Date.now()}`,
        workspace_id: frame.workspace_id ?? '',
        workflow_run_id: frame.workflow_run_id ?? runId ?? '',
        task_run_id: frame.task_run_id ?? null,
        sequence: frame.sequence ?? 0,
        event_type: frame.event_type,
        level,
        message: msg,
        payload: frame.payload ?? {},
        created_at: frame.created_at ?? new Date().toISOString(),
      };
      setStreamedLogs((prev) => {
        if (
          prev.some(
            (p) =>
              p.id === entry.id ||
              (entry.sequence > 0 && p.sequence === entry.sequence),
          )
        ) {
          return prev;
        }
        return [...prev.slice(-999), entry];
      });
    },
    [logsPaused, runId],
  );

  const runWsStatus = useWebSocketStream({
    enabled: Boolean(runId) && !isTerminal,
    scope: 'run',
    resourceId: runId ?? null,
    onEvent: handleRunEvent,
    onResync: () => {
      void queryClient.invalidateQueries({ queryKey: ['run-snapshot', runId] });
      void queryClient.invalidateQueries({ queryKey: ['run-attempts', runId] });
    },
  });

  useWebSocketStream({
    enabled: Boolean(runId) && !isTerminal,
    scope: 'run_logs',
    resourceId: runId ?? null,
    onEvent: handleLogEvent,
    onResync: () => {
      void queryClient.invalidateQueries({ queryKey: ['run-logs', runId] });
    },
  });

  const cancelMutation = useMutation({
    mutationFn: () => runsApi.cancel(runId!),
    onSuccess: () => {
      setConfirmCancel(false);
      void queryClient.invalidateQueries({ queryKey: ['run-snapshot', runId] });
      pushToast({ variant: 'info', title: 'Cancellation requested' });
    },
    onError: (err) => {
      pushToast({
        variant: 'error',
        title: 'Cancel failed',
        description: err instanceof ApiError ? err.message : 'Unexpected error',
      });
    },
  });

  const { flowNodes, flowEdges } = useMemo(() => {
    const def = versionQuery.data?.definition_snapshot;
    const taskByNodeKey = new Map(tasks.map((t) => [t.node_key, t]));

    if (!def) {
      const fallbackNodes: Node<DagNodeData>[] = tasks.map((t, idx) => ({
        id: t.node_key,
        type: 'dagNode',
        position: { x: 80 + idx * 250, y: 120 },
        data: {
          nodeKey: t.node_key,
          displayName: t.node_key,
          taskType: 'task',
          priority: t.priority,
          state: t.state,
          attemptCount: t.attempt_count,
          maxAttempts: t.max_attempts,
        },
      }));
      return { flowNodes: fallbackNodes, flowEdges: [] as Edge[] };
    }

    const hasPos = def.nodes.every(
      (n) => n.position && typeof n.position.x === 'number',
    );
    const autoPos = hasPos ? {} : autoLayoutDag(def.nodes, def.edges);

    const nodesOut: Node<DagNodeData>[] = def.nodes.map((n, idx) => {
      const tr = taskByNodeKey.get(n.node_key);
      return {
        id: n.node_key,
        type: 'dagNode',
        position: n.position ??
          autoPos[n.node_key] ?? { x: 80 + idx * 240, y: 120 },
        data: {
          nodeKey: n.node_key,
          displayName: n.display_name,
          taskType: n.task_type,
          priority: tr?.priority ?? n.priority,
          state: tr?.state,
          attemptCount: tr?.attempt_count,
          maxAttempts: tr?.max_attempts ?? n.max_attempts,
        },
      };
    });

    const edgesOut: Edge[] = def.edges.map((e) => {
      const srcState = taskByNodeKey.get(e.upstream_node_key)?.state;
      return {
        id: `${e.upstream_node_key}->${e.downstream_node_key}`,
        source: e.upstream_node_key,
        target: e.downstream_node_key,
        animated: srcState === 'RUNNING',
      };
    });

    return { flowNodes: nodesOut, flowEdges: edgesOut };
  }, [versionQuery.data, tasks]);

  const counts = useMemo(() => {
    const c: Record<TaskRunState, number> = {
      PENDING: 0,
      READY: 0,
      QUEUED: 0,
      RUNNING: 0,
      RETRY_WAIT: 0,
      SUCCEEDED: 0,
      FAILED: 0,
      SKIPPED: 0,
      CANCELLED: 0,
    };
    for (const t of tasks) c[t.state] = (c[t.state] ?? 0) + 1;
    return c;
  }, [tasks]);

  const selectedTask =
    tasks.find((t) => t.node_key === selectedTaskKey) ?? tasks[0] ?? null;
  const selectedAttempts = (attemptsQuery.data ?? []).filter(
    (a) => selectedTask && a.task_run_id === selectedTask.id,
  );

  const durationSec =
    run?.started_at && run?.finished_at
      ? `${((new Date(run.finished_at).getTime() - new Date(run.started_at).getTime()) / 1000).toFixed(2)}s`
      : run?.started_at
        ? 'Running...'
        : '—';

  if (snapshotQuery.isLoading) {
    return (
      <div className="h-64 animate-pulse rounded-xl bg-[var(--tfx-bg-surface)]" />
    );
  }

  if (!run) {
    return (
      <div className="rounded-xl border border-red-500/30 bg-red-500/10 p-6 text-sm text-red-400">
        Workflow run not found or you do not have permission to view it.
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-4 rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-5">
        <div>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-xl font-semibold">
              {workflowQuery.data?.name ?? 'Workflow Run'}
            </h1>
            <StatusBadge status={run.state} />
            <span className="rounded bg-[var(--tfx-bg-base)] px-2 py-0.5 font-mono text-xs text-[var(--tfx-text-muted)]">
              v{versionQuery.data?.version_number ?? '?'} · {run.trigger_type}
            </span>
            {!isTerminal ? (
              <span className="text-xs text-indigo-400">
                Stream: {runWsStatus}
              </span>
            ) : null}
          </div>
          <div className="mt-2 flex flex-wrap gap-4 font-mono text-xs text-[var(--tfx-text-secondary)]">
            <span>Run: {run.id}</span>
            <span>Duration: {durationSec}</span>
            <span>
              Seq: #{snapshotQuery.data?.last_event_seq ?? run.last_event_seq}
            </span>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <Link
            to={`/builder/${run.workflow_id}`}
            className="rounded-lg border border-[var(--tfx-border-subtle)] px-3 py-1.5 text-xs font-medium hover:bg-[var(--tfx-bg-elevated)]"
          >
            Open Workflow
          </Link>
          {can('runs:cancel') ? (
            <button
              type="button"
              disabled={isTerminal || cancelMutation.isPending}
              onClick={() => setConfirmCancel(true)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-1.5 text-xs font-medium text-red-400 hover:bg-red-500/20 disabled:opacity-40"
            >
              <Ban className="h-3.5 w-3.5" />
              Cancel Run
            </button>
          ) : null}
        </div>
      </div>

      {/* Progress Strip */}
      <div className="grid grid-cols-3 gap-2 sm:grid-cols-7">
        {(
          [
            ['Succeeded', counts.SUCCEEDED, 'text-green-400'],
            ['Running', counts.RUNNING, 'text-amber-400'],
            ['Queued', counts.QUEUED, 'text-purple-400'],
            ['Pending', counts.PENDING, 'text-zinc-400'],
            ['Retry Wait', counts.RETRY_WAIT, 'text-orange-400'],
            ['Failed', counts.FAILED, 'text-red-400'],
            [
              'Skipped/Cancel',
              counts.SKIPPED + counts.CANCELLED,
              'text-zinc-500',
            ],
          ] as const
        ).map(([label, val, cls]) => (
          <div
            key={label}
            className="rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] px-3 py-2 text-center"
          >
            <div className={`text-lg font-semibold ${cls}`}>{val}</div>
            <div className="text-[11px] text-[var(--tfx-text-muted)]">
              {label}
            </div>
          </div>
        ))}
      </div>

      {/* Tabs */}
      <div className="flex gap-2 border-b border-[var(--tfx-border-subtle)] pb-2 text-xs font-medium">
        <button
          type="button"
          onClick={() => setActiveTab('dag')}
          className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 ${
            activeTab === 'dag'
              ? 'bg-indigo-600 text-white'
              : 'text-[var(--tfx-text-secondary)]'
          }`}
        >
          <GitBranch className="h-3.5 w-3.5" />
          Live DAG
        </button>
        <button
          type="button"
          onClick={() => setActiveTab('timeline')}
          className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 ${
            activeTab === 'timeline'
              ? 'bg-indigo-600 text-white'
              : 'text-[var(--tfx-text-secondary)]'
          }`}
        >
          <Clock className="h-3.5 w-3.5" />
          Timeline (Gantt)
        </button>
        <button
          type="button"
          onClick={() => setActiveTab('logs')}
          className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 ${
            activeTab === 'logs'
              ? 'bg-indigo-600 text-white'
              : 'text-[var(--tfx-text-secondary)]'
          }`}
        >
          <ScrollText className="h-3.5 w-3.5" />
          Live Logs ({liveLogs.length})
        </button>
      </div>

      {activeTab === 'dag' ? (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <div className="h-[440px] overflow-hidden rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] lg:col-span-8">
            <ReactFlow
              nodes={flowNodes}
              edges={flowEdges}
              nodeTypes={NODE_TYPES}
              onNodeClick={(_, node) => setSelectedTaskKey(node.id)}
              nodesDraggable={false}
              nodesConnectable={false}
              fitView
            >
              <Background gap={18} size={1} />
              <Controls />
            </ReactFlow>
          </div>

          <aside className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-4 lg:col-span-4">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--tfx-text-muted)]">
              Task Inspector
            </h2>
            {!selectedTask ? (
              <p className="mt-4 text-xs text-[var(--tfx-text-muted)]">
                No task selected.
              </p>
            ) : (
              <div className="mt-3 space-y-3 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-sm font-semibold">
                    {selectedTask.node_key}
                  </span>
                  <StatusBadge status={selectedTask.state} />
                </div>
                <div className="grid grid-cols-2 gap-2 rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] p-2.5">
                  <div>
                    <span className="text-[var(--tfx-text-muted)]">
                      Attempts:
                    </span>{' '}
                    {selectedTask.attempt_count}/{selectedTask.max_attempts}
                  </div>
                  <div>
                    <span className="text-[var(--tfx-text-muted)]">
                      Priority:
                    </span>{' '}
                    {selectedTask.priority}
                  </div>
                </div>

                {selectedTask.error_summary ? (
                  <div className="rounded-lg border border-red-500/30 bg-red-500/10 p-2.5 text-red-400">
                    {selectedTask.error_summary}
                  </div>
                ) : null}

                <div>
                  <div className="mb-1 font-medium text-[var(--tfx-text-secondary)]">
                    Attempts ({selectedAttempts.length})
                  </div>
                  <div className="max-h-32 space-y-1.5 overflow-y-auto">
                    {selectedAttempts.map((a) => (
                      <div
                        key={a.id}
                        className="rounded border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] p-2"
                      >
                        <div className="flex justify-between font-mono">
                          <span>Attempt #{a.attempt_number}</span>
                          <span>{a.state}</span>
                        </div>
                        <div className="text-[11px] text-[var(--tfx-text-muted)]">
                          Worker:{' '}
                          {a.worker_id ? a.worker_id.slice(0, 8) : 'unassigned'}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                {selectedTask.result_payload ? (
                  <div>
                    <div className="mb-1 font-medium text-[var(--tfx-text-secondary)]">
                      Result Payload
                    </div>
                    <pre className="max-h-36 overflow-auto rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] p-2 font-mono text-[11px]">
                      {JSON.stringify(selectedTask.result_payload, null, 2)}
                    </pre>
                  </div>
                ) : null}
              </div>
            )}
          </aside>
        </div>
      ) : activeTab === 'timeline' ? (
        <ExecutionTimeline tasks={tasks} attempts={attemptsQuery.data ?? []} />
      ) : (
        <LiveLogViewer
          logs={liveLogs}
          taskFilterOptions={tasks.map((t) => ({
            id: t.id,
            nodeKey: t.node_key,
          }))}
          paused={logsPaused}
          onTogglePause={() => setLogsPaused((v) => !v)}
          onClearDisplay={() => {
            setLogsCleared(true);
            setStreamedLogs([]);
          }}
        />
      )}

      <ConfirmDialog
        open={confirmCancel}
        destructive
        title="Cancel workflow run?"
        description="Running tasks will be marked cancelled and pending downstream tasks will not execute."
        confirmLabel="Cancel Run"
        loading={cancelMutation.isPending}
        onCancel={() => setConfirmCancel(false)}
        onConfirm={() => cancelMutation.mutate()}
      />
    </div>
  );
}
