import { useEffect, useMemo, useRef, useState } from 'react';
import { useVirtualizer } from '@tanstack/react-virtual';
import { Copy, Download, Pause, Play, Search, Trash2 } from 'lucide-react';
import type { TaskExecutionLogRead } from '../types/api';

interface LiveLogViewerProps {
  logs: TaskExecutionLogRead[];
  taskFilterOptions?: Array<{ id: string; nodeKey: string }>;
  paused: boolean;
  onTogglePause: () => void;
  onClearDisplay: () => void;
}

const LEVEL_COLORS: Record<string, string> = {
  ERROR: 'text-red-400',
  WARNING: 'text-amber-400',
  WARN: 'text-amber-400',
  INFO: 'text-indigo-400',
  DEBUG: 'text-zinc-400',
};

export function LiveLogViewer({
  logs,
  taskFilterOptions = [],
  paused,
  onTogglePause,
  onClearDisplay,
}: LiveLogViewerProps) {
  const [search, setSearch] = useState('');
  const [levelFilter, setLevelFilter] = useState<string>('ALL');
  const [taskFilter, setTaskFilter] = useState<string>('ALL');
  const [autoScroll, setAutoScroll] = useState(true);
  const parentRef = useRef<HTMLDivElement | null>(null);

  const filteredLogs = useMemo(() => {
    const q = search.trim().toLowerCase();
    return logs.filter((item) => {
      if (levelFilter !== 'ALL' && item.level.toUpperCase() !== levelFilter)
        return false;
      if (taskFilter !== 'ALL' && item.task_run_id !== taskFilter) return false;
      if (
        q &&
        !item.message.toLowerCase().includes(q) &&
        !item.event_type.toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [logs, levelFilter, taskFilter, search]);

  const virtualizer = useVirtualizer({
    count: filteredLogs.length,
    getScrollElement: () => parentRef.current,
    estimateSize: () => 30,
    overscan: 12,
  });

  useEffect(() => {
    if (autoScroll && !paused && filteredLogs.length > 0) {
      virtualizer.scrollToIndex(filteredLogs.length - 1, { align: 'end' });
    }
  }, [filteredLogs.length, autoScroll, paused, virtualizer]);

  const copyLogs = async () => {
    const text = filteredLogs
      .map((l) => `[${l.created_at}] [${l.level}] #${l.sequence} ${l.message}`)
      .join('\n');
    await navigator.clipboard.writeText(text);
  };

  const downloadLogs = () => {
    const text = filteredLogs
      .map((l) => `[${l.created_at}] [${l.level}] #${l.sequence} ${l.message}`)
      .join('\n');
    const blob = new Blob([text], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `taskflowx-logs-${Date.now()}.log`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)]">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--tfx-border-subtle)] p-3">
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--tfx-text-muted)]" />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search logs..."
              aria-label="Search logs"
              className="rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] py-1 pl-8 pr-2.5 text-xs focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <select
            aria-label="Filter log level"
            value={levelFilter}
            onChange={(e) => setLevelFilter(e.target.value)}
            className="rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-2.5 py-1 text-xs"
          >
            <option value="ALL">All Levels</option>
            <option value="INFO">INFO</option>
            <option value="WARNING">WARNING</option>
            <option value="ERROR">ERROR</option>
          </select>

          {taskFilterOptions.length > 0 ? (
            <select
              aria-label="Filter by task"
              value={taskFilter}
              onChange={(e) => setTaskFilter(e.target.value)}
              className="rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-2.5 py-1 text-xs"
            >
              <option value="ALL">All Tasks</option>
              {taskFilterOptions.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.nodeKey}
                </option>
              ))}
            </select>
          ) : null}
        </div>

        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          <label className="inline-flex items-center gap-1.5 px-2">
            <input
              type="checkbox"
              checked={autoScroll}
              onChange={(e) => setAutoScroll(e.target.checked)}
            />
            Auto-scroll
          </label>
          <button
            type="button"
            onClick={onTogglePause}
            className="inline-flex items-center gap-1 rounded-lg border border-[var(--tfx-border-subtle)] px-2.5 py-1 hover:bg-[var(--tfx-bg-elevated)]"
          >
            {paused ? (
              <Play className="h-3 w-3" />
            ) : (
              <Pause className="h-3 w-3" />
            )}
            {paused ? 'Resume' : 'Pause'}
          </button>
          <button
            type="button"
            onClick={() => void copyLogs()}
            className="inline-flex items-center gap-1 rounded-lg border border-[var(--tfx-border-subtle)] px-2.5 py-1 hover:bg-[var(--tfx-bg-elevated)]"
          >
            <Copy className="h-3 w-3" />
            Copy
          </button>
          <button
            type="button"
            onClick={downloadLogs}
            className="inline-flex items-center gap-1 rounded-lg border border-[var(--tfx-border-subtle)] px-2.5 py-1 hover:bg-[var(--tfx-bg-elevated)]"
          >
            <Download className="h-3 w-3" />
            Download
          </button>
          <button
            type="button"
            onClick={onClearDisplay}
            className="inline-flex items-center gap-1 rounded-lg border border-[var(--tfx-border-subtle)] px-2.5 py-1 hover:bg-[var(--tfx-bg-elevated)]"
            title="Clear local display only (stored logs remain intact)"
          >
            <Trash2 className="h-3 w-3" />
            Clear
          </button>
        </div>
      </div>

      <div
        ref={parentRef}
        className="h-80 overflow-y-auto bg-[var(--tfx-bg-base)] p-3 font-mono text-xs"
        role="log"
        aria-live="polite"
      >
        {filteredLogs.length === 0 ? (
          <div className="flex h-full items-center justify-center text-[var(--tfx-text-muted)]">
            No log lines match the current filter.
          </div>
        ) : (
          <div
            style={{
              height: `${virtualizer.getTotalSize()}px`,
              width: '100%',
              position: 'relative',
            }}
          >
            {virtualizer.getVirtualItems().map((vRow) => {
              const log = filteredLogs[vRow.index];
              const lvlClass =
                LEVEL_COLORS[log.level.toUpperCase()] ?? 'text-zinc-300';
              return (
                <div
                  key={log.id}
                  style={{
                    position: 'absolute',
                    top: 0,
                    left: 0,
                    width: '100%',
                    height: `${vRow.size}px`,
                    transform: `translateY(${vRow.start}px)`,
                  }}
                  className="flex items-center gap-2.5 truncate whitespace-nowrap"
                >
                  <span className="shrink-0 text-[11px] text-[var(--tfx-text-muted)]">
                    {new Date(log.created_at).toLocaleTimeString()}
                  </span>
                  <span className={`w-14 shrink-0 font-semibold ${lvlClass}`}>
                    {log.level}
                  </span>
                  <span className="shrink-0 text-[var(--tfx-text-muted)]">
                    #{log.sequence}
                  </span>
                  <span className="truncate text-[var(--tfx-text-primary)]">
                    {log.message}
                  </span>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
