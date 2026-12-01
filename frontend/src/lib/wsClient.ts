import { monitoringApi } from '../api/endpoints';
import type { WsLifecycleFrame, WsScope } from '../types/api';

export type WsConnectionStatus =
  'connected' | 'reconnecting' | 'disconnected' | 'synchronizing';

export interface WsSubscriptionOptions {
  scope: WsScope;
  resourceId: string | null;
  initialAfterSeq?: number;
  onEvent: (frame: WsLifecycleFrame) => void;
  onStatusChange?: (status: WsConnectionStatus) => void;
  onResync?: () => void;
}

function buildWsUrl(
  scope: WsScope,
  resourceId: string | null,
  ticket: string,
  afterSeq: number,
): string {
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  const host = window.location.host;
  const qs = `?ticket=${encodeURIComponent(ticket)}&after_seq=${afterSeq}`;

  switch (scope) {
    case 'workspace':
      return `${protocol}//${host}/api/v1/ws/workspaces/${resourceId}${qs}`;
    case 'run':
      return `${protocol}//${host}/api/v1/ws/runs/${resourceId}${qs}`;
    case 'run_logs':
      return `${protocol}//${host}/api/v1/ws/runs/${resourceId}/logs${qs}`;
    case 'workers':
      return `${protocol}//${host}/api/v1/ws/workers${qs}`;
  }
}

export class ManagedWebSocket {
  private readonly opts: WsSubscriptionOptions;
  private lastSeq: number;
  private closed = false;
  private socket: WebSocket | null = null;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private attempt = 0;

  constructor(opts: WsSubscriptionOptions) {
    this.opts = opts;
    this.lastSeq = opts.initialAfterSeq ?? 0;
  }

  start(): void {
    this.closed = false;
    void this.connect();
  }

  stop(): void {
    this.closed = true;
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    if (this.socket) {
      this.socket.onopen = null;
      this.socket.onmessage = null;
      this.socket.onerror = null;
      this.socket.onclose = null;
      this.socket.close();
      this.socket = null;
    }
    this.opts.onStatusChange?.('disconnected');
  }

  getLastSeq(): number {
    return this.lastSeq;
  }

  private async connect(): Promise<void> {
    if (this.closed) return;
    this.opts.onStatusChange?.(
      this.attempt > 0 ? 'reconnecting' : 'synchronizing',
    );

    try {
      const ticketResp = await monitoringApi.issueWsTicket(
        this.opts.scope,
        this.opts.resourceId,
      );
      if (this.closed) return;

      const url = buildWsUrl(
        this.opts.scope,
        this.opts.resourceId,
        ticketResp.ticket,
        this.lastSeq,
      );
      const ws = new WebSocket(url);
      this.socket = ws;

      ws.onopen = () => {
        if (this.closed) {
          ws.close();
          return;
        }
        const wasReconnect = this.attempt > 0;
        this.attempt = 0;
        this.opts.onStatusChange?.('connected');
        if (wasReconnect) {
          this.opts.onResync?.();
        }
      };

      ws.onmessage = (msg) => {
        try {
          const frame = JSON.parse(String(msg.data)) as WsLifecycleFrame;
          if (frame.type === 'ping') return;
          if (typeof frame.sequence === 'number') {
            if (frame.sequence <= this.lastSeq) return;
            this.lastSeq = frame.sequence;
          }
          this.opts.onEvent(frame);
        } catch {
          // Ignore malformed non-JSON frames
        }
      };

      ws.onerror = () => {
        // onclose handles reconnect
      };

      ws.onclose = (ev) => {
        this.socket = null;
        if (this.closed) return;
        // 1008 policy/auth violation should not spin indefinitely
        if (ev.code === 1008) {
          this.opts.onStatusChange?.('disconnected');
          return;
        }
        this.scheduleReconnect();
      };
    } catch {
      if (!this.closed) {
        this.scheduleReconnect();
      }
    }
  }

  private scheduleReconnect(): void {
    this.attempt += 1;
    this.opts.onStatusChange?.('reconnecting');
    const baseMs = Math.min(30000, 1000 * 2 ** Math.min(this.attempt - 1, 5));
    const jitterMs = Math.floor(Math.random() * 500);
    this.reconnectTimer = setTimeout(() => {
      void this.connect();
    }, baseMs + jitterMs);
  }
}
