import { describe, expect, it, vi } from 'vitest';
import { ManagedWebSocket } from '../lib/wsClient';
import { monitoringApi } from '../api/endpoints';
import type { WsLifecycleFrame } from '../types/api';

class FakeWebSocket {
  static instances: FakeWebSocket[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((ev: { data: string }) => void) | null = null;
  onerror: (() => void) | null = null;
  onclose: ((ev: { code: number }) => void) | null = null;
  readonly url: string;
  closed = false;

  constructor(url: string) {
    this.url = url;
    FakeWebSocket.instances.push(this);
  }

  close() {
    this.closed = true;
  }
}

describe('ManagedWebSocket', () => {
  it('mints a single-use ticket, ignores pings, deduplicates sequences, and tracks cursor', async () => {
    FakeWebSocket.instances = [];
    vi.stubGlobal('WebSocket', FakeWebSocket);
    const ticketSpy = vi
      .spyOn(monitoringApi, 'issueWsTicket')
      .mockResolvedValue({
        ticket: 'tkt-abc',
        expires_in_seconds: 30,
        scope: 'run',
        resource_id: 'run-1',
      });

    const received: WsLifecycleFrame[] = [];
    const client = new ManagedWebSocket({
      scope: 'run',
      resourceId: 'run-1',
      initialAfterSeq: 2,
      onEvent: (f) => received.push(f),
    });

    client.start();
    await vi.waitFor(() => expect(FakeWebSocket.instances).toHaveLength(1));
    expect(ticketSpy).toHaveBeenCalledWith('run', 'run-1');

    const sock = FakeWebSocket.instances[0];
    expect(sock.url).toContain('ticket=tkt-abc');
    expect(sock.url).toContain('after_seq=2');

    sock.onopen?.();
    sock.onmessage?.({ data: JSON.stringify({ type: 'ping', ts: 'now' }) });
    sock.onmessage?.({
      data: JSON.stringify({ type: 'event', sequence: 2, event_type: 'dup' }),
    });
    sock.onmessage?.({
      data: JSON.stringify({
        type: 'event',
        sequence: 3,
        event_type: 'task.started',
      }),
    });
    sock.onmessage?.({
      data: JSON.stringify({
        type: 'event',
        sequence: 3,
        event_type: 'task.started',
      }),
    });

    expect(received).toHaveLength(1);
    expect(received[0].sequence).toBe(3);
    expect(client.getLastSeq()).toBe(3);

    client.stop();
    expect(sock.closed).toBe(true);
  });
});
