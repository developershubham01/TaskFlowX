import { create } from 'zustand';
import type { NotificationRead, WsLifecycleFrame } from '../types/api';

export interface NotificationItem {
  id: string;
  eventId?: string | null;
  eventType: string;
  title: string;
  description: string;
  runId: string | null;
  createdAt: string;
  read: boolean;
  severity: 'info' | 'success' | 'warning' | 'error';
}

interface NotificationState {
  items: NotificationItem[];
  hydrateFromServer: (records: NotificationRead[]) => void;
  addFromEvent: (frame: WsLifecycleFrame) => void;
  markRead: (id: string) => void;
  markAllRead: () => void;
  clear: () => void;
}

const MAX_NOTIFICATIONS = 50;

function classifyEvent(
  frame: WsLifecycleFrame,
): Omit<NotificationItem, 'id' | 'read'> | null {
  const et = frame.event_type;
  if (!et || et === 'task.log') return null;

  const runId = frame.workflow_run_id ?? null;
  const createdAt = frame.created_at ?? new Date().toISOString();
  const nodeKey =
    typeof frame.payload?.node_key === 'string' ? frame.payload.node_key : null;

  switch (et) {
    case 'workflow.completed':
      return {
        eventType: et,
        title: 'Workflow run succeeded',
        description: runId
          ? `Run ${runId.slice(0, 8)} completed.`
          : 'Workflow completed.',
        runId,
        createdAt,
        severity: 'success',
      };
    case 'workflow.failed':
      return {
        eventType: et,
        title: 'Workflow run failed',
        description: runId
          ? `Run ${runId.slice(0, 8)} failed.`
          : 'Workflow failed.',
        runId,
        createdAt,
        severity: 'error',
      };
    case 'task.retry_scheduled':
    case 'task.retrying':
      return {
        eventType: et,
        title: `Task retrying${nodeKey ? `: ${nodeKey}` : ''}`,
        description:
          typeof frame.payload?.message === 'string'
            ? frame.payload.message
            : 'Automatic retry scheduled.',
        runId,
        createdAt,
        severity: 'warning',
      };
    case 'worker.status':
      return {
        eventType: et,
        title: 'Worker status changed',
        description:
          typeof frame.payload?.status === 'string'
            ? `Worker is now ${frame.payload.status}`
            : 'Worker fleet status updated.',
        runId: null,
        createdAt,
        severity: frame.payload?.status === 'OFFLINE' ? 'warning' : 'info',
      };
    case 'schedule.triggered':
      return {
        eventType: et,
        title: 'Cron schedule triggered',
        description: runId
          ? `Triggered run ${runId.slice(0, 8)}.`
          : 'Scheduled workflow started.',
        runId,
        createdAt,
        severity: 'info',
      };
    default:
      return null;
  }
}

export const useNotificationStore = create<NotificationState>((set) => ({
  items: [],

  hydrateFromServer: (records) =>
    set(() => ({
      items: records.slice(0, MAX_NOTIFICATIONS).map((r) => ({
        id: r.id,
        eventId: r.event_id,
        eventType: r.event_type,
        title: r.title,
        description: r.description,
        runId: r.workflow_run_id,
        createdAt: r.created_at,
        read: r.is_read,
        severity:
          r.severity === 'success' ||
          r.severity === 'warning' ||
          r.severity === 'error'
            ? r.severity
            : 'info',
      })),
    })),

  addFromEvent: (frame) => {
    const info = classifyEvent(frame);
    if (!info) return;
    const dedupId =
      frame.id ??
      `${frame.stream_key ?? 'stream'}:${frame.sequence ?? Date.now()}`;
    set((state) => {
      if (
        state.items.some(
          (item) =>
            item.id === dedupId ||
            (frame.id != null && item.eventId === frame.id),
        )
      ) {
        return state;
      }
      const next: NotificationItem[] = [
        { id: dedupId, eventId: frame.id ?? null, read: false, ...info },
        ...state.items,
      ].slice(0, MAX_NOTIFICATIONS);
      return { items: next };
    });
  },

  markRead: (id) =>
    set((state) => ({
      items: state.items.map((item) =>
        item.id === id ? { ...item, read: true } : item,
      ),
    })),

  markAllRead: () =>
    set((state) => ({
      items: state.items.map((item) => ({ ...item, read: true })),
    })),

  clear: () => set({ items: [] }),
}));
