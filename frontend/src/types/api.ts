export type TaskPriority = 'CRITICAL' | 'HIGH' | 'NORMAL' | 'LOW';

export type WorkflowRunState =
  'PENDING' | 'QUEUED' | 'RUNNING' | 'SUCCEEDED' | 'FAILED' | 'CANCELLED';

export type TaskRunState =
  | 'PENDING'
  | 'READY'
  | 'QUEUED'
  | 'RUNNING'
  | 'RETRY_WAIT'
  | 'SUCCEEDED'
  | 'FAILED'
  | 'SKIPPED'
  | 'CANCELLED';

export type TriggerType = 'MANUAL' | 'SCHEDULED' | 'API';
export type MisfirePolicy = 'SKIP' | 'FIRE_ONCE' | 'CATCH_UP';
export type WorkerStatus = 'ONLINE' | 'BUSY' | 'OFFLINE' | 'DRAINING';

export interface UserRead {
  id: string;
  email: string;
  username: string;
  full_name: string;
  is_active: boolean;
  is_superuser: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string | null;
  token_type: string;
  expires_in: number;
  user: UserRead;
}

export interface WorkspaceRead {
  id: string;
  name: string;
  slug: string;
  description: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface MemberRead {
  user_id: string;
  email: string;
  username: string;
  full_name: string;
  role_name: string;
  created_at: string;
}

export interface AuditLogRead {
  id: string;
  workspace_id: string | null;
  actor_user_id: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  details: Record<string, unknown>;
  created_at: string;
}

export interface JsonSchemaProperty {
  type?: string;
  title?: string;
  description?: string;
  default?: unknown;
  minimum?: number;
  maximum?: number;
  minLength?: number;
  maxLength?: number;
  enum?: string[];
}

export interface JsonSchemaObject {
  type?: string;
  title?: string;
  description?: string;
  properties?: Record<string, JsonSchemaProperty>;
  required?: string[];
}

export interface TaskTypeMetadata {
  task_type: string;
  category: string;
  description: string;
  execution_mode: string;
  default_timeout_seconds: number;
  retryable: boolean;
  required_dependencies: string[];
  input_schema: JsonSchemaObject;
  output_schema: JsonSchemaObject;
}

export interface TaskNodeInput {
  node_key: string;
  display_name: string;
  task_type: string;
  priority: TaskPriority;
  max_attempts: number;
  timeout_seconds: number;
  retry_backoff_seconds: number;
  config: Record<string, unknown>;
  position?: { x: number; y: number } | null;
}

export interface TaskEdgeInput {
  upstream_node_key: string;
  downstream_node_key: string;
}

export interface WorkflowDagDefinition {
  nodes: TaskNodeInput[];
  edges: TaskEdgeInput[];
}

export interface WorkflowRead {
  id: string;
  workspace_id: string;
  name: string;
  description: string | null;
  is_active: boolean;
  lock_version: number;
  draft_definition: WorkflowDagDefinition;
  created_by_user_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface TaskDefinitionRead {
  id: string;
  workflow_version_id: string;
  node_key: string;
  display_name: string;
  task_type: string;
  priority: TaskPriority;
  max_attempts: number;
  timeout_seconds: number;
  retry_backoff_seconds: number;
  config: Record<string, unknown>;
}

export interface TaskDependencyRead {
  id: string;
  upstream_task_id: string;
  downstream_task_id: string;
}

export interface WorkflowVersionRead {
  id: string;
  workflow_id: string;
  version_number: number;
  dag_checksum: string;
  is_published: boolean;
  definition_snapshot: WorkflowDagDefinition;
  created_by_user_id: string | null;
  created_at: string;
  task_definitions: TaskDefinitionRead[];
  dependencies: TaskDependencyRead[];
}

export interface WorkflowValidateResponse {
  valid: boolean;
  topological_order: string[];
  node_count: number;
  edge_count: number;
}

export interface TaskRunRead {
  id: string;
  workspace_id: string;
  workflow_run_id: string;
  task_definition_id: string;
  node_key: string;
  execution_key: string;
  state: TaskRunState;
  priority: TaskPriority;
  attempt_count: number;
  max_attempts: number;
  timeout_seconds: number;
  next_retry_at: string | null;
  result_payload: Record<string, unknown> | null;
  error_summary: string | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
}

export interface TaskAttemptRead {
  id: string;
  task_run_id: string;
  worker_id: string | null;
  attempt_number: number;
  state: string;
  started_at: string | null;
  finished_at: string | null;
  lease_expires_at: string | null;
  error_summary: string | null;
}

export interface WorkflowRunRead {
  id: string;
  workspace_id: string;
  workflow_id: string;
  workflow_version_id: string;
  schedule_id: string | null;
  scheduled_for: string | null;
  trigger_type: TriggerType;
  idempotency_key: string | null;
  state: WorkflowRunState;
  last_event_seq: number;
  trigger_payload: Record<string, unknown>;
  cancel_requested_at: string | null;
  started_at: string | null;
  finished_at: string | null;
  created_by_user_id: string | null;
  created_at: string;
}

export interface WorkflowRunDetailRead extends WorkflowRunRead {
  task_runs: TaskRunRead[];
}

export interface TaskExecutionLogRead {
  id: string;
  workspace_id: string;
  workflow_run_id: string;
  task_run_id: string | null;
  sequence: number;
  event_type: string;
  level: string;
  message: string;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface ScheduleRead {
  id: string;
  workspace_id: string;
  workflow_id: string;
  workflow_version_id: string | null;
  cron_expression: string;
  timezone: string;
  enabled: boolean;
  misfire_policy: MisfirePolicy;
  lock_version: number;
  next_fire_at: string | null;
  last_fire_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ExecutionEventRead {
  id: string;
  stream_key: string;
  sequence: number;
  event_type: string;
  workspace_id: string | null;
  workflow_run_id: string | null;
  task_run_id: string | null;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface EventReplayResponse {
  stream_key: string;
  after_seq: number;
  last_seq: number;
  events: ExecutionEventRead[];
}

export interface RunSnapshotResponse {
  run: WorkflowRunRead;
  task_runs: TaskRunRead[];
  last_event_seq: number;
}

export interface MonitoringOverview {
  workspaces_count: number;
  runs: Record<string, number>;
  tasks: Record<string, number>;
}

export interface WorkspaceMonitoring {
  workspace_id: string;
  active_workflows: number;
  total_runs: number;
  runs_by_state: Record<string, number>;
  success_rate_percent: number;
}

export interface WorkerInstanceRead {
  id: string;
  worker_key: string;
  hostname: string;
  worker_version: string;
  status: WorkerStatus;
  max_concurrency: number;
  active_tasks: number;
  last_heartbeat_at: string;
}

export interface QueueStats {
  queued_tasks_by_priority: Record<string, number>;
  total_queued: number;
}

export interface SchedulerStats {
  active_runs: number;
  enabled_schedules: number;
  recent_schedulers: Array<{
    worker_key: string;
    last_heartbeat_at: string;
    status: string;
  }>;
}

export interface DispatcherStats {
  outbox_by_status: Record<string, number>;
}

export type WsScope = 'workspace' | 'run' | 'run_logs' | 'workers';

export interface WsTicketResponse {
  ticket: string;
  expires_in_seconds: number;
  scope: WsScope;
  resource_id: string | null;
}

export interface WsLifecycleFrame {
  type: 'event' | 'ping';
  id?: string;
  stream_key?: string;
  sequence?: number;
  event_type?: string;
  workspace_id?: string | null;
  workflow_run_id?: string | null;
  task_run_id?: string | null;
  payload?: Record<string, unknown>;
  created_at?: string;
  ts?: string;
}

export interface HealthReadinessResponse {
  status: 'ready' | 'not_ready';
  dependencies: Record<string, 'up' | 'down'>;
}

export interface NotificationRead {
  id: string;
  workspace_id: string | null;
  workflow_run_id: string | null;
  event_id: string | null;
  event_type: string;
  severity: string;
  title: string;
  description: string;
  is_read: boolean;
  created_at: string;
}

export interface AnalyticsBucket {
  bucket: string;
  total: number;
  succeeded: number;
  failed: number;
  cancelled: number;
  other: number;
}

export interface WorkspaceAnalyticsResponse {
  workspace_id: string;
  range: '24h' | '7d' | '30d' | '90d' | 'all';
  granularity: 'hour' | 'day';
  total_runs: number;
  succeeded: number;
  failed: number;
  cancelled: number;
  success_rate_percent: number;
  avg_duration_seconds: number | null;
  p50_duration_seconds: number | null;
  p95_duration_seconds: number | null;
  total_tasks: number;
  succeeded_tasks: number;
  total_retries: number;
  trigger_counts: Record<string, number>;
  buckets: AnalyticsBucket[];
}
