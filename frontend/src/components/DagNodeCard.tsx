import { memo } from 'react';
import { Handle, Position, type NodeProps } from '@xyflow/react';
import { StatusBadge } from './StatusBadge';
import type { TaskPriority, TaskRunState } from '../types/api';

export interface DagNodeData extends Record<string, unknown> {
  nodeKey: string;
  displayName: string;
  taskType: string;
  priority: TaskPriority;
  state?: TaskRunState;
  attemptCount?: number;
  maxAttempts?: number;
}

const STATE_RING: Record<string, string> = {
  PENDING: 'border-zinc-500/50',
  READY: 'border-blue-500/70',
  QUEUED: 'border-purple-500/70',
  RUNNING: 'border-amber-400 ring-2 ring-amber-400/25',
  RETRY_WAIT: 'border-orange-500/80',
  SUCCEEDED: 'border-green-500/80',
  FAILED: 'border-red-500 ring-2 ring-red-500/20',
  SKIPPED: 'border-zinc-600/40 opacity-70',
  CANCELLED: 'border-zinc-500/60',
};

export const DagNodeCard = memo(function DagNodeCard({
  data,
  selected,
}: NodeProps) {
  const nodeData = data as DagNodeData;
  const ring = nodeData.state
    ? (STATE_RING[nodeData.state] ?? 'border-zinc-500/50')
    : 'border-[var(--tfx-border-strong)]';

  return (
    <div
      className={`min-w-[205px] max-w-[230px] rounded-xl border bg-[var(--tfx-bg-surface)] px-3.5 py-2.5 shadow-md transition ${ring} ${
        selected ? 'ring-2 ring-indigo-500' : ''
      }`}
    >
      <Handle
        type="target"
        position={Position.Left}
        className="!h-3 !w-3 !border-2 !border-[var(--tfx-bg-surface)] !bg-indigo-500"
      />

      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="truncate text-xs font-semibold text-[var(--tfx-text-primary)]">
            {nodeData.displayName}
          </div>
          <div className="truncate font-mono text-[10px] text-[var(--tfx-text-muted)]">
            {nodeData.nodeKey}
          </div>
        </div>
        <span className="shrink-0 rounded bg-indigo-500/15 px-1.5 py-0.5 text-[10px] font-medium text-indigo-400">
          {nodeData.priority}
        </span>
      </div>

      <div className="mt-2 flex items-center justify-between gap-2">
        <span className="truncate font-mono text-[10px] text-[var(--tfx-text-secondary)]">
          {nodeData.taskType}
        </span>
        {nodeData.state ? (
          <StatusBadge
            status={nodeData.state}
            className="!px-2 !py-0 !text-[10px]"
          />
        ) : null}
      </div>

      {typeof nodeData.attemptCount === 'number' &&
      nodeData.attemptCount > 0 ? (
        <div className="mt-1 text-[10px] text-[var(--tfx-text-muted)]">
          Attempt {nodeData.attemptCount}/{nodeData.maxAttempts ?? '?'}
        </div>
      ) : null}

      <Handle
        type="source"
        position={Position.Right}
        className="!h-3 !w-3 !border-2 !border-[var(--tfx-bg-surface)] !bg-violet-500"
      />
    </div>
  );
});
