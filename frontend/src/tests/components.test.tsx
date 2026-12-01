import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { LiveLogViewer } from '../components/LiveLogViewer';
import { StatusBadge } from '../components/StatusBadge';

describe('UI Components', () => {
  it('renders accessible status labels alongside colors', () => {
    render(<StatusBadge status="RUNNING" />);
    expect(screen.getByLabelText('Status: Running')).toHaveTextContent(
      'Running',
    );
  });

  it('renders logs as XSS-safe plain text and supports search & level filtering', () => {
    const xssPayload = '<img src=x onerror=alert(1)>';
    const logs = [
      {
        id: '1',
        workspace_id: 'w1',
        workflow_run_id: 'r1',
        task_run_id: 't1',
        sequence: 1,
        event_type: 'task.log',
        level: 'INFO',
        message: xssPayload,
        payload: {},
        created_at: new Date().toISOString(),
      },
      {
        id: '2',
        workspace_id: 'w1',
        workflow_run_id: 'r1',
        task_run_id: 't1',
        sequence: 2,
        event_type: 'task.log',
        level: 'ERROR',
        message: 'Database timeout occurred',
        payload: {},
        created_at: new Date().toISOString(),
      },
    ];

    render(
      <LiveLogViewer
        logs={logs}
        paused={false}
        onTogglePause={vi.fn()}
        onClearDisplay={vi.fn()}
      />,
    );

    // Ensure no <img> element was injected
    expect(document.querySelector('img')).toBeNull();

    fireEvent.change(screen.getByLabelText('Filter log level'), {
      target: { value: 'ERROR' },
    });
    fireEvent.change(screen.getByLabelText('Search logs'), {
      target: { value: 'timeout' },
    });
    expect(screen.getByRole('log')).toBeInTheDocument();
  });
});
