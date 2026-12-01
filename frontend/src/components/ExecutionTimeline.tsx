import { useMemo, useState } from 'react';
import type { TaskAttemptRead, TaskRunRead } from '../types/api';

interface ExecutionTimelineProps {
  tasks: TaskRunRead[];
  attempts: TaskAttemptRead[];
}

const BAR_COLOR: Record<string, string> = {
  SUCCEEDED: 'bg-green-500',
  FAILED: 'bg-red-500',
  RUNNING: 'bg-amber-400 animate-pulse',
  RETRY_WAIT: 'bg-orange-500',
  QUEUED: 'bg-purple-500',
  CANCELLED: 'bg-zinc-500',
};

export function ExecutionTimeline({ tasks, attempts }: ExecutionTimelineProps) {
  const [zoom, setZoom] = useState<1 | 2 | 4>(1);

  const taskById = useMemo(() => {
    const m = new Map<string, TaskRunRead>();
    for (const t of tasks) m.set(t.id, t);
    return m;
  }, [tasks]);

  const rows = useMemo(() => {
    if (attempts.length > 0) {
      return attempts.map((a) => {
        const task = taskById.get(a.task_run_id);
        return {
          id: a.id,
          label: `${task?.node_key ?? a.task_run_id.slice(0, 8)} #${a.attempt_number}`,
          state: a.state,
          startedAt: a.started_at,
          finishedAt: a.finished_at,
          workerId: a.worker_id,
        };
      });
    }
    return tasks.map((t) => ({
      id: t.id,
      label: t.node_key,
      state: t.state,
      startedAt: t.started_at,
      finishedAt: t.finished_at,
      workerId: null,
    }));
  }, [attempts, tasks, taskById]);

  const bounds = useMemo(() => {
    const starts = rows
      .map((r) => (r.startedAt ? new Date(r.startedAt).getTime() : null))
      .filter((v): v is number => v !== null);
    if (starts.length === 0) return null;
    const minStart = Math.min(...starts);
    const ends = rows.map((r) =>
      r.finishedAt
        ? new Date(r.finishedAt).getTime()
        : r.startedAt
          ? new Date(r.startedAt).getTime() + 1000
          : minStart,
    );
    const maxEnd = Math.max(...ends, minStart + 1000);
    return { minStart, maxEnd, span: Math.max(1000, maxEnd - minStart) };
  }, [rows]);

  if (!bounds) {
    return (
      <div className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-8 text-center text-sm text-[var(--tfx-text-muted)]">
        Timeline will appear once at least one task attempt starts executing.
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-4">
      <div className="mb-4 flex items-center justify-between">
        <div>
          <h3 className="text-sm font-semibold">
            Execution Timeline (Actual Timestamps)
          </h3>
          <p className="text-xs text-[var(--tfx-text-muted)]">
            Span: {(bounds.span / 1000).toFixed(2)}s across {rows.length}{' '}
            attempt(s)
          </p>
        </div>
        <div className="inline-flex rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] p-0.5 text-xs">
          {([1, 2, 4] as const).map((z) => (
            <button
              key={z}
              type="button"
              onClick={() => setZoom(z)}
              className={`rounded px-2 py-1 ${zoom === z ? 'bg-indigo-600 text-white' : ''}`}
            >
              {z}x
            </button>
          ))}
        </div>
      </div>

      <div className="overflow-x-auto">
        <div style={{ minWidth: `${zoom * 100}%` }} className="space-y-2.5">
          {rows.map((row) => {
            const startMs = row.startedAt
              ? new Date(row.startedAt).getTime()
              : null;
            const endMs = row.finishedAt
              ? new Date(row.finishedAt).getTime()
              : startMs !== null
                ? bounds.maxEnd
                : null;
            const leftPct =
              startMs !== null
                ? ((startMs - bounds.minStart) / bounds.span) * 100
                : 0;
            const widthPct =
              startMs !== null && endMs !== null
                ? Math.max(1.5, ((endMs - startMs) / bounds.span) * 100)
                : 0;
            const durationText =
              startMs !== null && row.finishedAt
                ? `${((new Date(row.finishedAt).getTime() - startMs) / 1000).toFixed(2)}s`
                : startMs !== null
                  ? 'in progress'
                  : 'not started';

            return (
              <div
                key={row.id}
                className="grid grid-cols-12 items-center gap-3 text-xs"
              >
                <div
                  className="col-span-3 truncate font-mono text-[11px]"
                  title={row.label}
                >
                  {row.label}
                </div>
                <div className="col-span-7 relative h-6 rounded bg-[var(--tfx-bg-base)]">
                  {startMs !== null ? (
                    <div
                      className={`absolute top-1 h-4 rounded ${BAR_COLOR[row.state] ?? 'bg-indigo-500'}`}
                      style={{
                        left: `${leftPct}%`,
                        width: `${Math.min(100 - leftPct, widthPct)}%`,
                      }}
                      title={`${row.label} (${row.state}) · ${durationText}${
                        row.workerId
                          ? ` · worker ${row.workerId.slice(0, 8)}`
                          : ''
                      }`}
                    />
                  ) : (
                    <span className="px-2 text-[10px] leading-6 text-[var(--tfx-text-muted)]">
                      Pending
                    </span>
                  )}
                </div>
                <div className="col-span-2 text-right font-mono text-[11px] text-[var(--tfx-text-secondary)]">
                  {durationText}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
