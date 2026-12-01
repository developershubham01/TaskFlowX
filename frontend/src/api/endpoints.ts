import { apiRequest, readCookie } from './client';
import type {
  AuditLogRead,
  DispatcherStats,
  EventReplayResponse,
  HealthReadinessResponse,
  MemberRead,
  MisfirePolicy,
  MonitoringOverview,
  NotificationRead,
  QueueStats,
  RunSnapshotResponse,
  ScheduleRead,
  SchedulerStats,
  TaskAttemptRead,
  TaskExecutionLogRead,
  TaskRunRead,
  TaskTypeMetadata,
  TokenResponse,
  UserRead,
  WorkerInstanceRead,
  WorkflowDagDefinition,
  WorkflowRead,
  WorkflowRunDetailRead,
  WorkflowRunRead,
  WorkflowRunState,
  WorkflowValidateResponse,
  WorkflowVersionRead,
  WorkspaceAnalyticsResponse,
  WorkspaceMonitoring,
  WorkspaceRead,
  WsScope,
  WsTicketResponse,
} from '../types/api';

export const authApi = {
  register: (payload: {
    email: string;
    username: string;
    full_name: string;
    password: string;
  }) =>
    apiRequest<TokenResponse>('/api/v1/auth/register', {
      method: 'POST',
      body: payload,
      skipAuth: true,
    }),

  login: (payload: { email: string; password: string }) =>
    apiRequest<TokenResponse>('/api/v1/auth/login', {
      method: 'POST',
      body: payload,
      skipAuth: true,
    }),

  logout: () => {
    const csrf = readCookie('taskflowx_csrf');
    return apiRequest<void>('/api/v1/auth/logout', {
      method: 'POST',
      headers: csrf ? { 'X-CSRF-Token': csrf } : undefined,
      skipRefreshRetry: true,
    });
  },

  me: () => apiRequest<UserRead>('/api/v1/auth/me'),

  changePassword: (payload: {
    current_password: string;
    new_password: string;
  }) =>
    apiRequest<void>('/api/v1/auth/change-password', {
      method: 'POST',
      body: payload,
    }),
};

export const workspacesApi = {
  list: () => apiRequest<WorkspaceRead[]>('/api/v1/workspaces'),

  create: (payload: {
    name: string;
    slug: string;
    description?: string | null;
  }) =>
    apiRequest<WorkspaceRead>('/api/v1/workspaces', {
      method: 'POST',
      body: payload,
    }),

  update: (
    workspaceId: string,
    payload: { name?: string; description?: string | null },
  ) =>
    apiRequest<WorkspaceRead>(`/api/v1/workspaces/${workspaceId}`, {
      method: 'PATCH',
      body: payload,
    }),

  archive: (workspaceId: string) =>
    apiRequest<void>(`/api/v1/workspaces/${workspaceId}`, {
      method: 'DELETE',
    }),

  listMembers: (workspaceId: string) =>
    apiRequest<MemberRead[]>(`/api/v1/workspaces/${workspaceId}/members`),

  addMember: (
    workspaceId: string,
    payload: { email: string; role_name: string },
  ) =>
    apiRequest<MemberRead>(`/api/v1/workspaces/${workspaceId}/members`, {
      method: 'POST',
      body: payload,
    }),

  updateMemberRole: (workspaceId: string, userId: string, roleName: string) =>
    apiRequest<MemberRead>(
      `/api/v1/workspaces/${workspaceId}/members/${userId}`,
      {
        method: 'PATCH',
        body: { role_name: roleName },
      },
    ),

  removeMember: (workspaceId: string, userId: string) =>
    apiRequest<void>(`/api/v1/workspaces/${workspaceId}/members/${userId}`, {
      method: 'DELETE',
    }),

  listAuditLogs: (
    workspaceId: string,
    params?: { action?: string; limit?: number; offset?: number },
  ) => {
    const qs = new URLSearchParams();
    if (params?.action) qs.set('action', params.action);
    if (params?.limit !== undefined) qs.set('limit', String(params.limit));
    if (params?.offset !== undefined) qs.set('offset', String(params.offset));
    const q = qs.toString();
    return apiRequest<AuditLogRead[]>(
      `/api/v1/workspaces/${workspaceId}/audit-logs${q ? `?${q}` : ''}`,
    );
  },
};

export const workflowsApi = {
  listTaskTypes: () => apiRequest<TaskTypeMetadata[]>('/api/v1/task-types'),

  list: (
    workspaceId: string,
    params?: {
      is_active?: boolean;
      search?: string;
      sort_by?: 'created_at' | 'updated_at' | 'name';
      limit?: number;
      offset?: number;
    },
  ) => {
    const qs = new URLSearchParams();
    if (params?.is_active !== undefined)
      qs.set('is_active', String(params.is_active));
    if (params?.search) qs.set('search', params.search);
    if (params?.sort_by) qs.set('sort_by', params.sort_by);
    if (params?.limit !== undefined) qs.set('limit', String(params.limit));
    if (params?.offset !== undefined) qs.set('offset', String(params.offset));
    const q = qs.toString();
    return apiRequest<WorkflowRead[]>(
      `/api/v1/workspaces/${workspaceId}/workflows${q ? `?${q}` : ''}`,
    );
  },

  get: (workflowId: string) =>
    apiRequest<WorkflowRead>(`/api/v1/workflows/${workflowId}`),

  create: (
    workspaceId: string,
    payload: {
      name: string;
      description?: string | null;
      dag_definition: WorkflowDagDefinition;
      publish?: boolean;
    },
  ) =>
    apiRequest<WorkflowRead>(`/api/v1/workspaces/${workspaceId}/workflows`, {
      method: 'POST',
      body: payload,
    }),

  update: (
    workflowId: string,
    payload: {
      name?: string;
      description?: string | null;
      dag_definition?: WorkflowDagDefinition;
      expected_lock_version: number;
    },
  ) =>
    apiRequest<WorkflowRead>(`/api/v1/workflows/${workflowId}`, {
      method: 'PATCH',
      body: payload,
    }),

  archive: (workflowId: string) =>
    apiRequest<void>(`/api/v1/workflows/${workflowId}`, {
      method: 'DELETE',
    }),

  validate: (workflowId: string) =>
    apiRequest<WorkflowValidateResponse>(
      `/api/v1/workflows/${workflowId}/validate`,
      {
        method: 'POST',
      },
    ),

  publish: (workflowId: string, expectedLockVersion: number) =>
    apiRequest<WorkflowVersionRead>(`/api/v1/workflows/${workflowId}/publish`, {
      method: 'POST',
      body: { expected_lock_version: expectedLockVersion },
    }),

  listVersions: (workflowId: string) =>
    apiRequest<WorkflowVersionRead[]>(
      `/api/v1/workflows/${workflowId}/versions`,
    ),

  getVersion: (workflowId: string, versionId: string) =>
    apiRequest<WorkflowVersionRead>(
      `/api/v1/workflows/${workflowId}/versions/${versionId}`,
    ),
};

export const runsApi = {
  create: (
    workflowId: string,
    payload: {
      workflow_version_id?: string;
      trigger_payload?: Record<string, unknown>;
    },
    idempotencyKey: string,
  ) =>
    apiRequest<WorkflowRunRead>(`/api/v1/workflows/${workflowId}/runs`, {
      method: 'POST',
      body: payload,
      headers: { 'Idempotency-Key': idempotencyKey },
    }),

  listForWorkspace: (
    workspaceId: string,
    params?: {
      state?: WorkflowRunState;
      workflow_id?: string;
      trigger_type?: string;
      limit?: number;
      offset?: number;
    },
  ) => {
    const qs = new URLSearchParams();
    if (params?.state) qs.set('state', params.state);
    if (params?.workflow_id) qs.set('workflow_id', params.workflow_id);
    if (params?.trigger_type) qs.set('trigger_type', params.trigger_type);
    if (params?.limit !== undefined) qs.set('limit', String(params.limit));
    if (params?.offset !== undefined) qs.set('offset', String(params.offset));
    const q = qs.toString();
    return apiRequest<WorkflowRunRead[]>(
      `/api/v1/workspaces/${workspaceId}/runs${q ? `?${q}` : ''}`,
    );
  },

  listForWorkflow: (
    workflowId: string,
    params?: { limit?: number; offset?: number },
  ) => {
    const qs = new URLSearchParams();
    if (params?.limit !== undefined) qs.set('limit', String(params.limit));
    if (params?.offset !== undefined) qs.set('offset', String(params.offset));
    const q = qs.toString();
    return apiRequest<WorkflowRunRead[]>(
      `/api/v1/workflows/${workflowId}/runs${q ? `?${q}` : ''}`,
    );
  },

  get: (runId: string) =>
    apiRequest<WorkflowRunDetailRead>(`/api/v1/runs/${runId}`),

  getSnapshot: (runId: string) =>
    apiRequest<RunSnapshotResponse>(`/api/v1/runs/${runId}/snapshot`),

  listTasks: (runId: string) =>
    apiRequest<TaskRunRead[]>(`/api/v1/runs/${runId}/tasks`),

  listAttempts: (runId: string) =>
    apiRequest<TaskAttemptRead[]>(`/api/v1/runs/${runId}/attempts`),

  listEvents: (runId: string, afterSeq = 0, limit = 200) =>
    apiRequest<EventReplayResponse>(
      `/api/v1/runs/${runId}/events?after_seq=${afterSeq}&limit=${limit}`,
    ),

  listLogs: (
    runId: string,
    params?: {
      after_seq?: number;
      level?: string;
      search?: string;
      limit?: number;
    },
  ) => {
    const qs = new URLSearchParams();
    if (params?.after_seq !== undefined)
      qs.set('after_seq', String(params.after_seq));
    if (params?.level) qs.set('level', params.level);
    if (params?.search) qs.set('search', params.search);
    if (params?.limit !== undefined) qs.set('limit', String(params.limit));
    const q = qs.toString();
    return apiRequest<TaskExecutionLogRead[]>(
      `/api/v1/runs/${runId}/logs${q ? `?${q}` : ''}`,
    );
  },

  cancel: (runId: string) =>
    apiRequest<WorkflowRunRead>(`/api/v1/runs/${runId}/cancel`, {
      method: 'POST',
    }),
};

export const schedulesApi = {
  listForWorkspace: (workspaceId: string) =>
    apiRequest<ScheduleRead[]>(`/api/v1/workspaces/${workspaceId}/schedules`),

  listForWorkflow: (workflowId: string) =>
    apiRequest<ScheduleRead[]>(`/api/v1/workflows/${workflowId}/schedules`),

  create: (
    workflowId: string,
    payload: {
      name: string;
      cron_expression: string;
      timezone: string;
      enabled?: boolean;
      misfire_policy?: MisfirePolicy;
    },
  ) =>
    apiRequest<ScheduleRead>(`/api/v1/workflows/${workflowId}/schedules`, {
      method: 'POST',
      body: payload,
    }),

  update: (
    scheduleId: string,
    payload: {
      cron_expression?: string;
      timezone?: string;
      misfire_policy?: MisfirePolicy;
      expected_lock_version: number;
    },
  ) =>
    apiRequest<ScheduleRead>(`/api/v1/schedules/${scheduleId}`, {
      method: 'PATCH',
      body: payload,
    }),

  pause: (scheduleId: string) =>
    apiRequest<ScheduleRead>(`/api/v1/schedules/${scheduleId}/pause`, {
      method: 'POST',
    }),

  resume: (scheduleId: string) =>
    apiRequest<ScheduleRead>(`/api/v1/schedules/${scheduleId}/resume`, {
      method: 'POST',
    }),

  delete: (scheduleId: string) =>
    apiRequest<void>(`/api/v1/schedules/${scheduleId}`, { method: 'DELETE' }),
};

export const monitoringApi = {
  healthReady: () =>
    apiRequest<HealthReadinessResponse>('/health/ready', {
      skipAuth: true,
      timeoutMs: 5000,
    }),

  overview: () => apiRequest<MonitoringOverview>('/api/v1/monitoring/overview'),

  workspace: (workspaceId: string) =>
    apiRequest<WorkspaceMonitoring>(
      `/api/v1/monitoring/workspaces/${workspaceId}`,
    ),

  workers: () => apiRequest<WorkerInstanceRead[]>('/api/v1/monitoring/workers'),

  queues: () => apiRequest<QueueStats>('/api/v1/monitoring/queues'),

  scheduler: () => apiRequest<SchedulerStats>('/api/v1/monitoring/scheduler'),

  dispatcher: () =>
    apiRequest<DispatcherStats>('/api/v1/monitoring/dispatcher'),

  issueWsTicket: (scope: WsScope, resourceId: string | null) =>
    apiRequest<WsTicketResponse>('/api/v1/ws/tickets', {
      method: 'POST',
      body: { scope, resource_id: resourceId },
    }),

  analytics: (
    workspaceId: string,
    params?: {
      range?: '24h' | '7d' | '30d' | '90d' | 'all';
      granularity?: 'hour' | 'day';
    },
  ) => {
    const q = new URLSearchParams();
    if (params?.range) q.set('range', params.range);
    if (params?.granularity) q.set('granularity', params.granularity);
    const qs = q.toString();
    return apiRequest<WorkspaceAnalyticsResponse>(
      `/api/v1/workspaces/${workspaceId}/analytics${qs ? `?${qs}` : ''}`,
    );
  },

  listNotifications: (params?: {
    unread_only?: boolean;
    limit?: number;
    offset?: number;
  }) => {
    const q = new URLSearchParams();
    if (params?.unread_only !== undefined)
      q.set('unread_only', String(params.unread_only));
    if (params?.limit !== undefined) q.set('limit', String(params.limit));
    if (params?.offset !== undefined) q.set('offset', String(params.offset));
    const qs = q.toString();
    return apiRequest<NotificationRead[]>(
      `/api/v1/notifications${qs ? `?${qs}` : ''}`,
    );
  },

  markNotificationRead: (notificationId: string) =>
    apiRequest<NotificationRead>(
      `/api/v1/notifications/${notificationId}/read`,
      { method: 'POST' },
    ),

  markAllNotificationsRead: () =>
    apiRequest<{ updated: number }>('/api/v1/notifications/read-all', {
      method: 'POST',
    }),
};
