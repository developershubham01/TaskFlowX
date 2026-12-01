import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  authApi,
  monitoringApi,
  runsApi,
  schedulesApi,
  workflowsApi,
  workspacesApi,
} from '../api/endpoints';
import { useAuthStore } from '../stores/authStore';
import { useNotificationStore } from '../stores/notificationStore';
import { useUiStore } from '../stores/uiStore';

describe('Zustand stores (auth, notification, ui)', () => {
  afterEach(() => {
    useAuthStore.getState().clearSession();
    useNotificationStore.getState().clear();
    vi.restoreAllMocks();
  });

  it('manages authStore session, workspace selection, and expiry', () => {
    const user = {
      id: 'u1',
      email: 'a@taskflowx.local',
      username: 'user_a',
      full_name: 'User A',
      is_active: true,
      is_superuser: false,
      created_at: '2026-01-01T00:00:00Z',
    };
    useAuthStore.getState().setSession(user, 'tok-1');
    expect(useAuthStore.getState().isAuthenticated).toBe(true);
    expect(useAuthStore.getState().user?.email).toBe('a@taskflowx.local');

    useAuthStore.getState().setActiveWorkspace('ws-1');
    expect(useAuthStore.getState().activeWorkspaceId).toBe('ws-1');

    useAuthStore.getState().markSessionExpired();
    expect(useAuthStore.getState().sessionExpired).toBe(true);
    expect(useAuthStore.getState().isAuthenticated).toBe(false);

    useAuthStore.getState().clearSession();
    expect(useAuthStore.getState().user).toBeNull();
    expect(useAuthStore.getState().isAuthenticated).toBe(false);
  });

  it('hydrates, classifies, deduplicates, and marks notifications read', () => {
    const store = useNotificationStore.getState();
    store.hydrateFromServer([
      {
        id: 'n1',
        workspace_id: 'ws1',
        workflow_run_id: 'run1',
        event_id: 'ev1',
        event_type: 'workflow.completed',
        severity: 'success',
        title: 'Run succeeded',
        description: 'Done',
        is_read: false,
        created_at: '2026-12-01T00:00:00Z',
      },
    ]);
    expect(useNotificationStore.getState().items).toHaveLength(1);

    // Duplicate event_id should be ignored
    store.addFromEvent({
      type: 'event',
      id: 'ev1',
      event_type: 'workflow.completed',
      workflow_run_id: 'run1',
    });
    expect(useNotificationStore.getState().items).toHaveLength(1);

    // Add distinct events
    store.addFromEvent({
      type: 'event',
      id: 'ev2',
      event_type: 'workflow.failed',
      workflow_run_id: 'run2',
    });
    store.addFromEvent({
      type: 'event',
      id: 'ev3',
      event_type: 'task.retry_scheduled',
      workflow_run_id: 'run3',
      payload: { node_key: 'step_a', message: 'Retrying soon' },
    });
    store.addFromEvent({
      type: 'event',
      id: 'ev4',
      event_type: 'worker.status',
      payload: { status: 'OFFLINE' },
    });
    store.addFromEvent({
      type: 'event',
      id: 'ev5',
      event_type: 'schedule.triggered',
      workflow_run_id: 'run4',
    });
    // task.log should be ignored
    store.addFromEvent({ type: 'event', id: 'ev6', event_type: 'task.log' });

    expect(useNotificationStore.getState().items).toHaveLength(5);

    store.markRead('ev2');
    expect(
      useNotificationStore.getState().items.find((i) => i.id === 'ev2')?.read,
    ).toBe(true);

    store.markAllRead();
    expect(useNotificationStore.getState().items.every((i) => i.read)).toBe(
      true,
    );
  });

  it('toggles uiStore theme, sidebar, and autoRefresh', () => {
    const initialTheme = useUiStore.getState().theme;
    useUiStore.getState().toggleTheme();
    expect(useUiStore.getState().theme).not.toBe(initialTheme);

    const initialSidebar = useUiStore.getState().sidebarCollapsed;
    useUiStore.getState().toggleSidebar();
    expect(useUiStore.getState().sidebarCollapsed).toBe(!initialSidebar);

    useUiStore.getState().setAutoRefreshSeconds(30);
    expect(useUiStore.getState().autoRefreshSeconds).toBe(30);
  });
});

describe('API endpoints client wrappers', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('dispatches typed requests for auth, workspaces, workflows, runs, schedules, and monitoring', async () => {
    const fetchMock = vi.fn().mockImplementation(() =>
      Promise.resolve(
        new Response(JSON.stringify({}), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
      ),
    );
    vi.stubGlobal('fetch', fetchMock);

    await authApi.me();
    await authApi.changePassword({
      current_password: 'old',
      new_password: 'new',
    });
    await workspacesApi.list();
    await workspacesApi.create({ name: 'W', slug: 'w' });
    await workspacesApi.update('ws1', { name: 'W2' });
    await workspacesApi.listMembers('ws1');
    await workspacesApi.addMember('ws1', {
      email: 'b@x.com',
      role_name: 'viewer',
    });
    await workspacesApi.updateMemberRole('ws1', 'u2', 'operator');
    await workflowsApi.list('ws1', { search: 'etl', limit: 10 });
    await workflowsApi.get('wf1');
    await workflowsApi.listTaskTypes();
    await runsApi.listForWorkspace('ws1', { state: 'SUCCEEDED', limit: 20 });
    await runsApi.get('r1');
    await runsApi.listTasks('r1');
    await runsApi.listLogs('r1', { level: 'INFO', limit: 50 });
    await schedulesApi.listForWorkspace('ws1');
    await schedulesApi.pause('s1');
    await schedulesApi.resume('s1');
    await monitoringApi.overview();
    await monitoringApi.workspace('ws1');
    await monitoringApi.workers();
    await monitoringApi.queues();
    await monitoringApi.analytics('ws1', { range: '7d', granularity: 'day' });
    await monitoringApi.listNotifications({ unread_only: true, limit: 10 });
    await monitoringApi.markNotificationRead('n1');
    await monitoringApi.markAllNotificationsRead();

    expect(fetchMock).toHaveBeenCalledTimes(26);
  });
});
