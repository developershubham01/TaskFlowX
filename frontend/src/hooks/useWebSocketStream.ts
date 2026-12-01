import { useEffect, useRef, useState } from 'react';
import { ManagedWebSocket, type WsConnectionStatus } from '../lib/wsClient';
import type { WsLifecycleFrame, WsScope } from '../types/api';

interface UseWebSocketStreamOptions {
  enabled: boolean;
  scope: WsScope;
  resourceId: string | null;
  initialAfterSeq?: number;
  onEvent: (frame: WsLifecycleFrame) => void;
  onResync?: () => void;
}

export function useWebSocketStream({
  enabled,
  scope,
  resourceId,
  initialAfterSeq = 0,
  onEvent,
  onResync,
}: UseWebSocketStreamOptions): WsConnectionStatus {
  const [status, setStatus] = useState<WsConnectionStatus>('disconnected');
  const onEventRef = useRef(onEvent);
  const onResyncRef = useRef(onResync);

  useEffect(() => {
    onEventRef.current = onEvent;
    onResyncRef.current = onResync;
  }, [onEvent, onResync]);

  const canConnect = enabled && (scope === 'workers' || Boolean(resourceId));

  useEffect(() => {
    if (!canConnect) {
      return;
    }

    const client = new ManagedWebSocket({
      scope,
      resourceId,
      initialAfterSeq,
      onEvent: (frame) => onEventRef.current(frame),
      onStatusChange: (next) => setStatus(next),
      onResync: () => onResyncRef.current?.(),
    });
    client.start();

    return () => {
      client.stop();
    };
  }, [canConnect, scope, resourceId, initialAfterSeq]);

  return canConnect ? status : 'disconnected';
}
