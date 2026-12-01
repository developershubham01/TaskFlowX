import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import App from '../App';

const healthy = {
  status: 'ready',
  dependencies: { postgresql: 'up', rabbitmq: 'up', redis: 'up' },
};
const response = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status });

describe('service health', () => {
  it('shows loading then real dependency status', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response(healthy)));
    render(<App />);
    expect(screen.getByRole('status')).toHaveTextContent('Checking services');
    expect(await screen.findByText('Services ready')).toBeInTheDocument();
    expect(screen.getAllByText('Available')).toHaveLength(3);
  });

  it('handles a dependency outage reported with HTTP 503', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        response(
          {
            ...healthy,
            status: 'not_ready',
            dependencies: { ...healthy.dependencies, postgresql: 'down' },
          },
          503,
        ),
      ),
    );
    render(<App />);
    expect(await screen.findByText('Services unavailable')).toBeInTheDocument();
    expect(screen.getByText('Unavailable')).toBeInTheDocument();
  });

  it('explains degraded Redis', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        response({
          ...healthy,
          status: 'degraded',
          dependencies: { ...healthy.dependencies, redis: 'down' },
        }),
      ),
    );
    render(<App />);
    expect(await screen.findByText('Service degraded')).toBeInTheDocument();
    expect(
      screen.getByText(/caching and notifications are degraded/),
    ).toBeInTheDocument();
  });

  it('recovers from a network failure on explicit refresh', async () => {
    const fetch = vi
      .fn()
      .mockRejectedValueOnce(new Error('offline'))
      .mockResolvedValueOnce(response(healthy));
    vi.stubGlobal('fetch', fetch);
    render(<App />);
    expect(
      await screen.findByText(/Unable to reach the API/),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Refresh status' }));
    expect(await screen.findByText('Services ready')).toBeInTheDocument();
    expect(fetch).toHaveBeenCalledTimes(2);
  });

  it('does not display malformed responses as healthy', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(response({ status: 'ready' })),
    );
    render(<App />);
    expect(
      await screen.findByText(/Unable to reach the API/),
    ).toBeInTheDocument();
  });

  it('aborts in-flight requests when unmounted', async () => {
    const fetch = vi.fn().mockImplementation(() => new Promise(() => {}));
    vi.stubGlobal('fetch', fetch);
    const { unmount } = render(<App />);
    await waitFor(() => expect(fetch).toHaveBeenCalledTimes(1));
    const signal = fetch.mock.calls[0][1].signal as AbortSignal;
    unmount();
    expect(signal.aborted).toBe(true);
  });
});
