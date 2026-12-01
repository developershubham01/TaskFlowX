import type { TokenResponse } from '../types/api';

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: unknown;

  constructor(
    status: number,
    message: string,
    code = 'API_ERROR',
    details: unknown = null,
  ) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

const API_BASE =
  (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? '';

let inMemoryAccessToken: string | null = null;
let refreshInFlight: Promise<string | null> | null = null;
let onSessionExpiredCallback: (() => void) | null = null;

export function setAccessToken(token: string | null): void {
  inMemoryAccessToken = token;
}

export function getAccessToken(): string | null {
  return inMemoryAccessToken;
}

export function setOnSessionExpired(cb: (() => void) | null): void {
  onSessionExpiredCallback = cb;
}

export function readCookie(name: string): string | null {
  if (typeof document === 'undefined') return null;
  const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const match = document.cookie.match(new RegExp(`(?:^|; )${escaped}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : null;
}

export async function refreshAccessToken(): Promise<string | null> {
  if (refreshInFlight) {
    return refreshInFlight;
  }

  refreshInFlight = (async () => {
    try {
      const csrf = readCookie('taskflowx_csrf');
      const headers: Record<string, string> = {
        'Content-Type': 'application/json',
      };
      if (csrf) {
        headers['X-CSRF-Token'] = csrf;
      }
      const response = await fetch(`${API_BASE}/api/v1/auth/refresh`, {
        method: 'POST',
        credentials: 'include',
        headers,
      });
      if (!response.ok) {
        setAccessToken(null);
        return null;
      }
      const data = (await response.json()) as TokenResponse;
      setAccessToken(data.access_token);
      return data.access_token;
    } catch {
      setAccessToken(null);
      return null;
    } finally {
      refreshInFlight = null;
    }
  })();

  return refreshInFlight;
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE';
  body?: unknown;
  headers?: Record<string, string>;
  signal?: AbortSignal;
  timeoutMs?: number;
  skipAuth?: boolean;
  skipRefreshRetry?: boolean;
}

async function parseErrorResponse(response: Response): Promise<ApiError> {
  let message = `Request failed (${response.status})`;
  let code = `HTTP_${response.status}`;
  let details: unknown = null;

  try {
    const data = (await response.json()) as {
      detail?: unknown;
      message?: string;
      code?: string;
    };
    details = data;
    if (typeof data.detail === 'string') {
      message = data.detail;
    } else if (Array.isArray(data.detail)) {
      message = data.detail
        .map((item) =>
          typeof item === 'object' && item !== null && 'msg' in item
            ? String((item as { msg: unknown }).msg)
            : JSON.stringify(item),
        )
        .join('; ');
    } else if (typeof data.message === 'string') {
      message = data.message;
    }
    if (typeof data.code === 'string') {
      code = data.code;
    }
  } catch {
    // Non-JSON error body
  }

  if (response.status === 403 && code === 'HTTP_403') {
    code = 'FORBIDDEN';
  } else if (response.status === 404 && code === 'HTTP_404') {
    code = 'NOT_FOUND';
  } else if (response.status === 409 && code === 'HTTP_409') {
    code = 'CONFLICT';
  } else if (response.status === 429 && code === 'HTTP_429') {
    code = 'RATE_LIMITED';
  }

  return new ApiError(response.status, message, code, details);
}

export async function apiRequest<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const {
    method = 'GET',
    body,
    headers = {},
    signal,
    timeoutMs = 15000,
    skipAuth = false,
    skipRefreshRetry = false,
  } = options;

  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), timeoutMs);

  const onExternalAbort = () => controller.abort();
  if (signal) {
    if (signal.aborted) controller.abort();
    else signal.addEventListener('abort', onExternalAbort, { once: true });
  }

  const reqHeaders: Record<string, string> = {
    ...headers,
  };
  if (body !== undefined && !reqHeaders['Content-Type']) {
    reqHeaders['Content-Type'] = 'application/json';
  }
  if (!skipAuth && inMemoryAccessToken) {
    reqHeaders.Authorization = `Bearer ${inMemoryAccessToken}`;
  }

  try {
    const response = await fetch(`${API_BASE}${path}`, {
      method,
      credentials: 'include',
      headers: reqHeaders,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });

    if (response.status === 401 && !skipAuth && !skipRefreshRetry) {
      const nextToken = await refreshAccessToken();
      if (nextToken) {
        return apiRequest<T>(path, { ...options, skipRefreshRetry: true });
      }
      onSessionExpiredCallback?.();
      throw new ApiError(
        401,
        'Your session has expired. Please sign in again.',
        'SESSION_EXPIRED',
      );
    }

    if (!response.ok) {
      throw await parseErrorResponse(response);
    }

    if (response.status === 204) {
      return undefined as T;
    }

    return (await response.json()) as T;
  } finally {
    clearTimeout(timeoutId);
    if (signal) {
      signal.removeEventListener('abort', onExternalAbort);
    }
  }
}
