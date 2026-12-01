import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import App from '../App';
import { useAuthStore } from '../stores/authStore';

const response = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });

describe('App routing & auth bootstrap', () => {
  it('redirects unauthenticated users to login when refresh fails', async () => {
    useAuthStore.getState().clearSession();
    useAuthStore.getState().setInitializing(true);
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(response({ detail: 'Missing cookie' }, 401)),
    );

    render(<App />);
    expect(
      await screen.findByText(
        'Sign in to your workspace',
        {},
        { timeout: 4000 },
      ),
    ).toBeInTheDocument();
  });

  it('restores session via refresh + /auth/me and loads Overview', async () => {
    window.history.pushState({}, '', '/overview');
    useAuthStore.getState().clearSession();
    useAuthStore.getState().setInitializing(true);

    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith('/api/v1/auth/refresh')) {
        return Promise.resolve(
          response({
            access_token: 'tok-123',
            refresh_token: null,
            token_type: 'bearer',
            expires_in: 900,
            user: {
              id: 'u1',
              email: 'admin@taskflowx.local',
              username: 'admin',
              full_name: 'Admin User',
              is_active: true,
              is_superuser: false,
              created_at: new Date().toISOString(),
            },
          }),
        );
      }
      if (url.endsWith('/api/v1/auth/me')) {
        return Promise.resolve(
          response({
            id: 'u1',
            email: 'admin@taskflowx.local',
            username: 'admin',
            full_name: 'Admin User',
            is_active: true,
            is_superuser: false,
            created_at: new Date().toISOString(),
          }),
        );
      }
      if (url.endsWith('/api/v1/workspaces')) {
        return Promise.resolve(response([]));
      }
      if (url.includes('/api/v1/notifications')) {
        return Promise.resolve(response([]));
      }
      if (url.endsWith('/health/ready')) {
        return Promise.resolve(
          response({
            status: 'ready',
            dependencies: { postgresql: 'up', rabbitmq: 'up', redis: 'up' },
          }),
        );
      }
      return Promise.resolve(
        response({ workspaces_count: 0, runs: {}, tasks: {} }),
      );
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<App />);
    expect(
      await screen.findByText('Workspace Overview', {}, { timeout: 10_000 }),
    ).toBeInTheDocument();
  }, 15_000);
});
