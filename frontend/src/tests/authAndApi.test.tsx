import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { apiRequest, ApiError, setAccessToken } from '../api/client';
import LoginPage from '../pages/LoginPage';
import RegisterPage from '../pages/RegisterPage';

describe('API client single-flight refresh & error normalization', () => {
  it('coalesces concurrent 401 refreshes and retries with new token', async () => {
    setAccessToken('expired-token');
    let refreshCount = 0;

    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith('/api/v1/auth/refresh')) {
        refreshCount += 1;
        return Promise.resolve(
          new Response(JSON.stringify({ access_token: 'fresh-token' }), {
            status: 200,
          }),
        );
      }
      if (url.endsWith('/api/v1/workspaces')) {
        // First call with expired token -> 401; retry -> 200
        const callsToWs = fetchMock.mock.calls.filter(([u]) =>
          String(u).endsWith('/api/v1/workspaces'),
        ).length;
        if (callsToWs <= 2) {
          return Promise.resolve(
            new Response(JSON.stringify({ detail: 'Expired' }), {
              status: 401,
            }),
          );
        }
        return Promise.resolve(
          new Response(JSON.stringify([{ id: 'w1' }]), { status: 200 }),
        );
      }
      return Promise.resolve(new Response('{}', { status: 200 }));
    });
    vi.stubGlobal('fetch', fetchMock);

    const [r1, r2] = await Promise.all([
      apiRequest<Array<{ id: string }>>('/api/v1/workspaces'),
      apiRequest<Array<{ id: string }>>('/api/v1/workspaces'),
    ]);
    expect(refreshCount).toBe(1);
    expect(r1[0].id).toBe('w1');
    expect(r2[0].id).toBe('w1');
  });

  it('normalizes 409 conflicts into ApiError', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ detail: 'Version conflict' }), {
          status: 409,
        }),
      ),
    );
    await expect(
      apiRequest('/api/v1/workflows/1', { method: 'PATCH', body: {} }),
    ).rejects.toThrow(ApiError);
  });
});

describe('Auth forms', () => {
  it('validates login inputs and shows server errors', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ detail: 'Invalid credentials' }), {
          status: 401,
        }),
      ),
    );
    render(
      <MemoryRouter>
        <LoginPage />
      </MemoryRouter>,
    );

    fireEvent.change(screen.getByLabelText('Email'), {
      target: { value: 'user@example.com' },
    });
    fireEvent.change(screen.getByLabelText('Password'), {
      target: { value: 'wrongpass123' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }));

    await waitFor(() =>
      expect(screen.getByRole('alert')).toHaveTextContent(
        'Invalid credentials',
      ),
    );
  });

  it('renders password strength indicator on registration', () => {
    render(
      <MemoryRouter>
        <RegisterPage />
      </MemoryRouter>,
    );
    fireEvent.change(screen.getByLabelText('Password'), {
      target: { value: 'StrongPassword123!' },
    });
    expect(screen.getByText(/Strength: Strong/)).toBeInTheDocument();
  });
});
