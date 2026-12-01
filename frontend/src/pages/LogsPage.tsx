import { useCallback, useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { runsApi } from '../api/endpoints';
import { LiveLogViewer } from '../components/LiveLogViewer';
import { useWebSocketStream } from '../hooks/useWebSocketStream';
import { useActiveWorkspace } from '../hooks/useWorkspace';
import type { TaskExecutionLogRead, WsLifecycleFrame } from '../types/api';

export default function LogsPage() {
  const { activeWorkspaceId } = useActiveWorkspace();
  const [selectedRunId, setSelectedRunId] = useState('');
  const [paused, setPaused] = useState(false);
  const [cleared, setCleared] = useState(false);
  const [streamedLogs, setStreamedLogs] = useState<TaskExecutionLogRead[]>([]);

  const runsQuery = useQuery({
    queryKey: ['runs', 'for-logs', activeWorkspaceId],
    queryFn: () => runsApi.listForWorkspace(activeWorkspaceId!, { limit: 30 }),
    enabled: Boolean(activeWorkspaceId),
  });

  const activeRunId = selectedRunId || runsQuery.data?.[0]?.id || '';

  const logsQuery = useQuery({
    queryKey: ['run-logs', activeRunId],
    queryFn: () => runsApi.listLogs(activeRunId, { limit: 500 }),
    enabled: Boolean(activeRunId),
  });

  const logs = useMemo(() => {
    if (cleared) return streamedLogs;
    const base = logsQuery.data ?? [];
    const seen = new Set(base.map((l) => l.id));
    return [...base, ...streamedLogs.filter((l) => !seen.has(l.id))];
  }, [cleared, logsQuery.data, streamedLogs]);

  const onEvent = useCallback(
    (frame: WsLifecycleFrame) => {
      if (paused || frame.event_type !== 'task.log') return;
      const entry: TaskExecutionLogRead = {
        id: frame.id ?? `ws-${frame.sequence ?? Date.now()}`,
        workspace_id: frame.workspace_id ?? '',
        workflow_run_id: frame.workflow_run_id ?? activeRunId,
        task_run_id: frame.task_run_id ?? null,
        sequence: frame.sequence ?? 0,
        event_type: frame.event_type,
        level:
          typeof frame.payload?.level === 'string'
            ? frame.payload.level
            : 'INFO',
        message:
          typeof frame.payload?.message === 'string'
            ? frame.payload.message
            : '',
        payload: frame.payload ?? {},
        created_at: frame.created_at ?? new Date().toISOString(),
      };
      setStreamedLogs((prev) =>
        prev.some((p) => p.id === entry.id)
          ? prev
          : [...prev.slice(-999), entry],
      );
    },
    [paused, activeRunId],
  );

  const wsStatus = useWebSocketStream({
    enabled: Boolean(activeRunId),
    scope: 'run_logs',
    resourceId: activeRunId || null,
    onEvent,
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">
            Execution Logs
          </h1>
          <p className="mt-0.5 text-sm text-[var(--tfx-text-secondary)]">
            Stream and inspect redacted task execution logs ({wsStatus}).
          </p>
        </div>

        <select
          aria-label="Select workflow run"
          value={activeRunId}
          onChange={(e) => {
            setSelectedRunId(e.target.value);
            setStreamedLogs([]);
            setCleared(false);
          }}
          className="rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] px-3 py-2 font-mono text-xs"
        >
          {(runsQuery.data ?? []).map((r) => (
            <option key={r.id} value={r.id}>
              {r.id.slice(0, 8)} · {r.state} ·{' '}
              {new Date(r.created_at).toLocaleString()}
            </option>
          ))}
        </select>
      </div>

      <LiveLogViewer
        logs={logs}
        paused={paused}
        onTogglePause={() => setPaused((v) => !v)}
        onClearDisplay={() => {
          setCleared(true);
          setStreamedLogs([]);
        }}
      />
    </div>
  );
}
