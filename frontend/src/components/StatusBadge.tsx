import {
  AlertTriangle,
  Ban,
  CheckCircle2,
  Clock,
  Loader2,
  PauseCircle,
  RotateCcw,
  SkipForward,
  XCircle,
} from 'lucide-react';
import type {
  TaskRunState,
  WorkerStatus,
  WorkflowRunState,
} from '../types/api';

type AnyStatus = WorkflowRunState | TaskRunState | WorkerStatus | string;

interface StatusStyle {
  bg: string;
  text: string;
  border: string;
  label: string;
  icon: typeof Clock;
  spin?: boolean;
}

const STATUS_MAP: Record<string, StatusStyle> = {
  PENDING: {
    bg: 'bg-zinc-500/15',
    text: 'text-zinc-400',
    border: 'border-zinc-500/30',
    label: 'Pending',
    icon: Clock,
  },
  READY: {
    bg: 'bg-blue-500/15',
    text: 'text-blue-400',
    border: 'border-blue-500/30',
    label: 'Ready',
    icon: Clock,
  },
  QUEUED: {
    bg: 'bg-purple-500/15',
    text: 'text-purple-400',
    border: 'border-purple-500/30',
    label: 'Queued',
    icon: Clock,
  },
  RUNNING: {
    bg: 'bg-amber-500/15',
    text: 'text-amber-400',
    border: 'border-amber-500/30',
    label: 'Running',
    icon: Loader2,
    spin: true,
  },
  RETRY_WAIT: {
    bg: 'bg-orange-500/15',
    text: 'text-orange-400',
    border: 'border-orange-500/30',
    label: 'Retry Wait',
    icon: RotateCcw,
  },
  SUCCEEDED: {
    bg: 'bg-green-500/15',
    text: 'text-green-500',
    border: 'border-green-500/30',
    label: 'Succeeded',
    icon: CheckCircle2,
  },
  FAILED: {
    bg: 'bg-red-500/15',
    text: 'text-red-500',
    border: 'border-red-500/30',
    label: 'Failed',
    icon: XCircle,
  },
  SKIPPED: {
    bg: 'bg-zinc-500/10',
    text: 'text-zinc-500',
    border: 'border-zinc-500/20',
    label: 'Skipped',
    icon: SkipForward,
  },
  CANCELLED: {
    bg: 'bg-zinc-500/15',
    text: 'text-zinc-400',
    border: 'border-zinc-500/30',
    label: 'Cancelled',
    icon: Ban,
  },
  ONLINE: {
    bg: 'bg-green-500/15',
    text: 'text-green-500',
    border: 'border-green-500/30',
    label: 'Online',
    icon: CheckCircle2,
  },
  BUSY: {
    bg: 'bg-amber-500/15',
    text: 'text-amber-400',
    border: 'border-amber-500/30',
    label: 'Busy',
    icon: Loader2,
    spin: true,
  },
  DRAINING: {
    bg: 'bg-orange-500/15',
    text: 'text-orange-400',
    border: 'border-orange-500/30',
    label: 'Draining',
    icon: PauseCircle,
  },
  OFFLINE: {
    bg: 'bg-red-500/15',
    text: 'text-red-500',
    border: 'border-red-500/30',
    label: 'Offline',
    icon: AlertTriangle,
  },
};

export function StatusBadge({
  status,
  className = '',
}: {
  status: AnyStatus;
  className?: string;
}) {
  const key = String(status).toUpperCase();
  const style = STATUS_MAP[key] ?? {
    bg: 'bg-zinc-500/15',
    text: 'text-zinc-400',
    border: 'border-zinc-500/30',
    label: key,
    icon: Clock,
  };
  const Icon = style.icon;

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${style.bg} ${style.text} ${style.border} ${className}`}
      aria-label={`Status: ${style.label}`}
    >
      <Icon
        className={`h-3 w-3 shrink-0 ${style.spin ? 'animate-spin' : ''}`}
        aria-hidden="true"
      />
      <span>{style.label}</span>
    </span>
  );
}
