import { useCallback, useMemo, useState, type DragEvent } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  addEdge,
  Background,
  Controls,
  MiniMap,
  ReactFlow,
  ReactFlowProvider,
  useEdgesState,
  useNodesState,
  useReactFlow,
  type Connection,
  type Edge,
  type Node,
} from '@xyflow/react';
import {
  AlertTriangle,
  CheckCircle2,
  Copy,
  LayoutTemplate,
  Play,
  Plus,
  Redo2,
  Save,
  Search,
  Trash2,
  Undo2,
  UploadCloud,
} from 'lucide-react';
import { runsApi, workflowsApi } from '../api/endpoints';
import { ApiError } from '../api/client';
import { DagNodeCard, type DagNodeData } from '../components/DagNodeCard';
import { useToastStore } from '../components/ToastProvider';
import { useActiveWorkspace } from '../hooks/useWorkspace';
import { autoLayoutDag, validateDagClient } from '../lib/dag';
import type {
  TaskEdgeInput,
  TaskNodeInput,
  TaskPriority,
  TaskTypeMetadata,
  WorkflowDagDefinition,
} from '../types/api';

const NODE_TYPES = { dagNode: DagNodeCard };

interface BuilderNodeExtra extends TaskNodeInput {
  id: string;
}

interface Snapshot {
  nodes: Node<DagNodeData>[];
  edges: Edge[];
  configs: Record<string, BuilderNodeExtra>;
}

function toNodeKey(base: string, existing: Set<string>): string {
  const clean = base.replace(/[^a-zA-Z0-9_-]/g, '_');
  if (!existing.has(clean)) return clean;
  let idx = 2;
  while (existing.has(`${clean}_${idx}`)) idx += 1;
  return `${clean}_${idx}`;
}

function defaultConfigFromSchema(
  meta: TaskTypeMetadata,
): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  const props = meta.input_schema?.properties ?? {};
  for (const [k, prop] of Object.entries(props)) {
    if (prop.default !== undefined) out[k] = prop.default;
  }
  return out;
}

function buildInitialCanvasState(dag?: WorkflowDagDefinition) {
  if (!dag) {
    return {
      nodes: [] as Node<DagNodeData>[],
      edges: [] as Edge[],
      configs: {} as Record<string, BuilderNodeExtra>,
      firstNodeId: null as string | null,
      firstJson: '{}',
    };
  }
  const hasPositions = dag.nodes.every(
    (n) => n.position && typeof n.position.x === 'number',
  );
  const autoPos = hasPositions ? {} : autoLayoutDag(dag.nodes, dag.edges);

  const configs: Record<string, BuilderNodeExtra> = {};
  const nodes: Node<DagNodeData>[] = dag.nodes.map((n, idx) => {
    const pos = n.position ??
      autoPos[n.node_key] ?? { x: 80 + idx * 240, y: 120 };
    configs[n.node_key] = { ...n, id: n.node_key };
    return {
      id: n.node_key,
      type: 'dagNode',
      position: pos,
      data: {
        nodeKey: n.node_key,
        displayName: n.display_name,
        taskType: n.task_type,
        priority: n.priority,
      },
    };
  });
  const edges: Edge[] = dag.edges.map((e) => ({
    id: `${e.upstream_node_key}->${e.downstream_node_key}`,
    source: e.upstream_node_key,
    target: e.downstream_node_key,
    animated: false,
  }));
  const firstNodeId = nodes[0]?.id ?? null;
  const firstJson = firstNodeId
    ? JSON.stringify(configs[firstNodeId]?.config ?? {}, null, 2)
    : '{}';
  return { nodes, edges, configs, firstNodeId, firstJson };
}

interface BuilderCanvasProps {
  workflowId?: string;
  versionId: string | null;
  initialName: string;
  initialDesc: string;
  initialLockVersion: number;
  initialDag?: WorkflowDagDefinition;
  taskTypes: TaskTypeMetadata[];
  onReloadRequest: () => void;
}

function WorkflowBuilderCanvas({
  workflowId,
  versionId,
  initialName,
  initialDesc,
  initialLockVersion,
  initialDag,
  taskTypes,
  onReloadRequest,
}: BuilderCanvasProps) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const pushToast = useToastStore((s) => s.push);
  const { activeWorkspaceId, can } = useActiveWorkspace();
  const { screenToFlowPosition, fitView } = useReactFlow();

  const canWrite = can('workflows:write') && !versionId;
  const canPublish = can('workflows:publish') && !versionId;
  const canRun = can('runs:create');

  const initialState = useMemo(
    () => buildInitialCanvasState(initialDag),
    [initialDag],
  );

  const [wfName, setWfName] = useState(initialName);
  const [wfDesc, setWfDesc] = useState(initialDesc);
  const [lockVersion, setLockVersion] = useState(initialLockVersion);
  const [conflict409, setConflict409] = useState(false);
  const [dirty, setDirty] = useState(false);

  const [nodes, setNodes, onNodesChange] = useNodesState<Node<DagNodeData>>(
    initialState.nodes,
  );
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>(
    initialState.edges,
  );
  const [nodeConfigs, setNodeConfigs] = useState<
    Record<string, BuilderNodeExtra>
  >(initialState.configs);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(
    initialState.firstNodeId,
  );
  const [configJsonText, setConfigJsonText] = useState(initialState.firstJson);
  const [configJsonError, setConfigJsonError] = useState<string | null>(null);
  const [taskSearch, setTaskSearch] = useState('');

  const [history, setHistory] = useState<Snapshot[]>([]);
  const [redoStack, setRedoStack] = useState<Snapshot[]>([]);

  const pushSnapshot = useCallback(
    (
      n: Node<DagNodeData>[],
      e: Edge[],
      c: Record<string, BuilderNodeExtra>,
    ) => {
      setHistory((prev) => [
        ...prev.slice(-24),
        { nodes: n, edges: e, configs: c },
      ]);
      setRedoStack([]);
    },
    [],
  );

  const selectNode = useCallback(
    (nodeId: string | null, configsMap = nodeConfigs) => {
      setSelectedNodeId(nodeId);
      if (nodeId && configsMap[nodeId]) {
        setConfigJsonText(
          JSON.stringify(configsMap[nodeId].config ?? {}, null, 2),
        );
      } else {
        setConfigJsonText('{}');
      }
      setConfigJsonError(null);
    },
    [nodeConfigs],
  );

  const currentDag: WorkflowDagDefinition = useMemo(() => {
    const dagNodes: TaskNodeInput[] = nodes.map((n) => {
      const cfg = nodeConfigs[n.id];
      return {
        node_key: cfg?.node_key ?? n.id,
        display_name: cfg?.display_name ?? n.data.displayName,
        task_type: cfg?.task_type ?? n.data.taskType,
        priority: cfg?.priority ?? n.data.priority ?? 'NORMAL',
        max_attempts: cfg?.max_attempts ?? 3,
        timeout_seconds: cfg?.timeout_seconds ?? 300,
        retry_backoff_seconds: cfg?.retry_backoff_seconds ?? 5,
        config: cfg?.config ?? {},
        position: { x: Math.round(n.position.x), y: Math.round(n.position.y) },
      };
    });
    const dagEdges: TaskEdgeInput[] = edges.map((e) => ({
      upstream_node_key: e.source,
      downstream_node_key: e.target,
    }));
    return { nodes: dagNodes, edges: dagEdges };
  }, [nodes, edges, nodeConfigs]);

  const validation = useMemo(() => validateDagClient(currentDag), [currentDag]);

  const addTaskNode = useCallback(
    (meta: TaskTypeMetadata, position?: { x: number; y: number }) => {
      if (!canWrite) return;
      pushSnapshot(nodes, edges, nodeConfigs);
      const existingKeys = new Set(nodes.map((n) => n.id));
      const baseKey = meta.task_type.split('.').pop() ?? 'task';
      const nodeKey = toNodeKey(baseKey, existingKeys);
      const pos = position ?? {
        x: 100 + (nodes.length % 4) * 250,
        y: 80 + Math.floor(nodes.length / 4) * 130,
      };
      const defaultCfg = defaultConfigFromSchema(meta);

      const extra: BuilderNodeExtra = {
        id: nodeKey,
        node_key: nodeKey,
        display_name: nodeKey.replace(/_/g, ' '),
        task_type: meta.task_type,
        priority: 'NORMAL',
        max_attempts: meta.retryable ? 3 : 1,
        timeout_seconds: meta.default_timeout_seconds,
        retry_backoff_seconds: 5,
        config: defaultCfg,
        position: pos,
      };

      const newNode: Node<DagNodeData> = {
        id: nodeKey,
        type: 'dagNode',
        position: pos,
        data: {
          nodeKey,
          displayName: extra.display_name,
          taskType: extra.task_type,
          priority: extra.priority,
        },
      };

      const nextConfigs = { ...nodeConfigs, [nodeKey]: extra };
      setNodes((nds) => [...nds, newNode]);
      setNodeConfigs(nextConfigs);
      selectNode(nodeKey, nextConfigs);
      setDirty(true);
    },
    [canWrite, nodes, edges, nodeConfigs, pushSnapshot, setNodes, selectNode],
  );

  const onConnect = useCallback(
    (params: Connection) => {
      if (!canWrite || !params.source || !params.target) return;
      if (params.source === params.target) {
        pushToast({
          variant: 'error',
          title: 'Invalid edge',
          description: 'Self-dependency is not allowed.',
        });
        return;
      }
      const nextEdges = addEdge(
        {
          ...params,
          id: `${params.source}->${params.target}`,
        },
        edges,
      );
      const testDag: WorkflowDagDefinition = {
        nodes: currentDag.nodes,
        edges: nextEdges.map((e) => ({
          upstream_node_key: e.source,
          downstream_node_key: e.target,
        })),
      };
      const check = validateDagClient(testDag);
      if (!check.valid) {
        pushToast({
          variant: 'error',
          title: 'Cycle or invalid edge rejected',
          description: check.errors[0],
        });
        return;
      }
      pushSnapshot(nodes, edges, nodeConfigs);
      setEdges(nextEdges);
      setDirty(true);
    },
    [
      canWrite,
      edges,
      currentDag.nodes,
      nodes,
      nodeConfigs,
      pushSnapshot,
      setEdges,
      pushToast,
    ],
  );

  const onDragOver = useCallback((event: DragEvent) => {
    event.preventDefault();
    event.dataTransfer.dropEffect = 'move';
  }, []);

  const onDrop = useCallback(
    (event: DragEvent) => {
      event.preventDefault();
      if (!canWrite) return;
      const raw = event.dataTransfer.getData('application/taskflowx-task');
      if (!raw) return;
      try {
        const meta = JSON.parse(raw) as TaskTypeMetadata;
        const pos = screenToFlowPosition({
          x: event.clientX,
          y: event.clientY,
        });
        addTaskNode(meta, pos);
      } catch {
        // ignore invalid drag payload
      }
    },
    [canWrite, screenToFlowPosition, addTaskNode],
  );

  const handleUndo = useCallback(() => {
    if (history.length === 0) return;
    const prev = history[history.length - 1];
    setHistory((h) => h.slice(0, -1));
    setRedoStack((r) => [...r, { nodes, edges, configs: nodeConfigs }]);
    setNodes(prev.nodes);
    setEdges(prev.edges);
    setNodeConfigs(prev.configs);
    setDirty(true);
  }, [history, nodes, edges, nodeConfigs, setNodes, setEdges]);

  const handleRedo = useCallback(() => {
    if (redoStack.length === 0) return;
    const next = redoStack[redoStack.length - 1];
    setRedoStack((r) => r.slice(0, -1));
    setHistory((h) => [...h, { nodes, edges, configs: nodeConfigs }]);
    setNodes(next.nodes);
    setEdges(next.edges);
    setNodeConfigs(next.configs);
    setDirty(true);
  }, [redoStack, nodes, edges, nodeConfigs, setNodes, setEdges]);

  const handleDuplicateSelected = useCallback(() => {
    if (!canWrite || !selectedNodeId || !nodeConfigs[selectedNodeId]) return;
    const src = nodeConfigs[selectedNodeId];
    const srcNode = nodes.find((n) => n.id === selectedNodeId);
    const existingKeys = new Set(nodes.map((n) => n.id));
    const newKey = toNodeKey(`${src.node_key}_copy`, existingKeys);
    const pos = {
      x: (srcNode?.position.x ?? 100) + 40,
      y: (srcNode?.position.y ?? 100) + 60,
    };
    pushSnapshot(nodes, edges, nodeConfigs);
    const copyExtra: BuilderNodeExtra = {
      ...src,
      id: newKey,
      node_key: newKey,
      display_name: `${src.display_name} Copy`,
      position: pos,
    };
    const nextConfigs = { ...nodeConfigs, [newKey]: copyExtra };
    setNodes((nds) => [
      ...nds,
      {
        id: newKey,
        type: 'dagNode',
        position: pos,
        data: {
          nodeKey: newKey,
          displayName: copyExtra.display_name,
          taskType: copyExtra.task_type,
          priority: copyExtra.priority,
        },
      },
    ]);
    setNodeConfigs(nextConfigs);
    selectNode(newKey, nextConfigs);
    setDirty(true);
  }, [
    canWrite,
    selectedNodeId,
    nodeConfigs,
    nodes,
    edges,
    pushSnapshot,
    setNodes,
    selectNode,
  ]);

  const handleAutoLayout = useCallback(() => {
    const positions = autoLayoutDag(currentDag.nodes, currentDag.edges);
    setNodes((nds) =>
      nds.map((n) => ({
        ...n,
        position: positions[n.id] ?? n.position,
      })),
    );
    setDirty(true);
    setTimeout(() => void fitView({ padding: 0.2 }), 50);
  }, [currentDag.nodes, currentDag.edges, setNodes, fitView]);

  const handleDeleteSelected = useCallback(() => {
    if (!canWrite || !selectedNodeId) return;
    pushSnapshot(nodes, edges, nodeConfigs);
    setNodes((nds) => nds.filter((n) => n.id !== selectedNodeId));
    setEdges((eds) =>
      eds.filter(
        (e) => e.source !== selectedNodeId && e.target !== selectedNodeId,
      ),
    );
    setNodeConfigs((prev) => {
      const next = { ...prev };
      delete next[selectedNodeId];
      return next;
    });
    selectNode(null);
    setDirty(true);
  }, [
    canWrite,
    selectedNodeId,
    nodes,
    edges,
    nodeConfigs,
    pushSnapshot,
    setNodes,
    setEdges,
    selectNode,
  ]);

  const saveMutation = useMutation({
    mutationFn: async () => {
      if (!validation.valid) throw new Error(validation.errors[0]);
      if (configJsonError)
        throw new Error(`Fix JSON config first: ${configJsonError}`);
      if (!workflowId) {
        return workflowsApi.create(activeWorkspaceId!, {
          name: wfName.trim(),
          description: wfDesc.trim() || null,
          dag_definition: currentDag,
          publish: false,
        });
      }
      return workflowsApi.update(workflowId, {
        name: wfName.trim(),
        description: wfDesc.trim() || null,
        dag_definition: currentDag,
        expected_lock_version: lockVersion,
      });
    },
    onSuccess: (saved) => {
      setLockVersion(saved.lock_version);
      setDirty(false);
      setConflict409(false);
      void queryClient.invalidateQueries({ queryKey: ['workflows'] });
      void queryClient.invalidateQueries({ queryKey: ['workflow', saved.id] });
      pushToast({
        variant: 'success',
        title: 'Draft saved',
        description: `Revision #${saved.lock_version}`,
      });
      if (!workflowId) navigate(`/builder/${saved.id}`, { replace: true });
    },
    onError: (err) => {
      if (err instanceof ApiError && err.status === 409) setConflict409(true);
      pushToast({
        variant: 'error',
        title: 'Save failed',
        description: err instanceof Error ? err.message : 'Unexpected error',
      });
    },
  });

  const publishMutation = useMutation({
    mutationFn: async () => {
      let targetId = workflowId;
      let targetLock = lockVersion;
      if (!targetId) {
        const created = await workflowsApi.create(activeWorkspaceId!, {
          name: wfName.trim(),
          description: wfDesc.trim() || null,
          dag_definition: currentDag,
          publish: false,
        });
        targetId = created.id;
        targetLock = created.lock_version;
      } else if (dirty) {
        const updated = await workflowsApi.update(targetId, {
          name: wfName.trim(),
          description: wfDesc.trim() || null,
          dag_definition: currentDag,
          expected_lock_version: lockVersion,
        });
        targetLock = updated.lock_version;
      }
      const ver = await workflowsApi.publish(targetId, targetLock);
      return { workflowId: targetId, ver };
    },
    onSuccess: ({ workflowId: wfId, ver }) => {
      setDirty(false);
      void queryClient.invalidateQueries({ queryKey: ['workflows'] });
      void queryClient.invalidateQueries({ queryKey: ['workflow', wfId] });
      void queryClient.invalidateQueries({
        queryKey: ['workflow-versions', wfId],
      });
      pushToast({
        variant: 'success',
        title: `Published v${ver.version_number}`,
        description: `Checksum ${ver.dag_checksum.slice(0, 12)}`,
      });
      if (!workflowId) navigate(`/builder/${wfId}`, { replace: true });
    },
    onError: (err) => {
      if (err instanceof ApiError && err.status === 409) setConflict409(true);
      pushToast({
        variant: 'error',
        title: 'Publish failed',
        description: err instanceof Error ? err.message : 'Unexpected error',
      });
    },
  });

  const runMutation = useMutation({
    mutationFn: () =>
      runsApi.create(
        workflowId!,
        { trigger_payload: { source: 'builder' } },
        `builder-${workflowId}-${crypto.randomUUID()}`,
      ),
    onSuccess: (run) => {
      pushToast({
        variant: 'success',
        title: 'Run started',
        description: run.id.slice(0, 8),
      });
      navigate(`/runs/${run.id}`);
    },
    onError: (err) => {
      pushToast({
        variant: 'error',
        title: 'Cannot start run',
        description:
          err instanceof ApiError ? err.message : 'Publish the workflow first.',
      });
    },
  });

  const updateSelectedField = (patch: Partial<BuilderNodeExtra>) => {
    if (!selectedNodeId || !canWrite) return;
    setNodeConfigs((prev) => {
      const curr = prev[selectedNodeId];
      if (!curr) return prev;
      return { ...prev, [selectedNodeId]: { ...curr, ...patch } };
    });
    setNodes((nds) =>
      nds.map((n) =>
        n.id === selectedNodeId
          ? {
              ...n,
              data: {
                ...n.data,
                displayName: patch.display_name ?? n.data.displayName,
                priority: patch.priority ?? n.data.priority,
              },
            }
          : n,
      ),
    );
    setDirty(true);
  };

  const selectedConfig = selectedNodeId ? nodeConfigs[selectedNodeId] : null;
  const selectedTaskMeta = useMemo(
    () =>
      taskTypes.find((t) => t.task_type === selectedConfig?.task_type) ?? null,
    [taskTypes, selectedConfig?.task_type],
  );

  const groupedTasks = useMemo(() => {
    const q = taskSearch.trim().toLowerCase();
    const groups = new Map<string, TaskTypeMetadata[]>();
    for (const item of taskTypes) {
      if (
        q &&
        !item.task_type.toLowerCase().includes(q) &&
        !item.description.toLowerCase().includes(q)
      ) {
        continue;
      }
      const list = groups.get(item.category) ?? [];
      list.push(item);
      groups.set(item.category, list);
    }
    return Array.from(groups.entries());
  }, [taskTypes, taskSearch]);

  return (
    <div className="flex h-[calc(100vh-8.5rem)] min-h-[600px] flex-col gap-3">
      {/* Top Action Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] px-4 py-2.5">
        <div className="flex min-w-0 flex-1 flex-wrap items-center gap-3">
          <input
            aria-label="Workflow name"
            disabled={!canWrite}
            value={wfName}
            onChange={(e) => {
              setWfName(e.target.value);
              setDirty(true);
            }}
            className="min-w-[200px] rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-3 py-1.5 text-sm font-semibold focus:border-indigo-500 focus:outline-none disabled:opacity-70"
          />
          {dirty ? (
            <span className="rounded-full bg-amber-500/15 px-2.5 py-0.5 text-xs font-medium text-amber-400">
              Unsaved changes
            </span>
          ) : (
            <span className="inline-flex items-center gap-1 text-xs text-green-400">
              <CheckCircle2 className="h-3.5 w-3.5" />
              {validation.valid
                ? 'DAG valid'
                : `${validation.errors.length} issue(s)`}
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            disabled={!canWrite || history.length === 0}
            onClick={handleUndo}
            className="rounded-lg border border-[var(--tfx-border-subtle)] p-1.5 text-xs disabled:opacity-40"
            title="Undo"
            aria-label="Undo"
          >
            <Undo2 className="h-4 w-4" />
          </button>
          <button
            type="button"
            disabled={!canWrite || redoStack.length === 0}
            onClick={handleRedo}
            className="rounded-lg border border-[var(--tfx-border-subtle)] p-1.5 text-xs disabled:opacity-40"
            title="Redo"
            aria-label="Redo"
          >
            <Redo2 className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={handleAutoLayout}
            className="inline-flex items-center gap-1 rounded-lg border border-[var(--tfx-border-subtle)] px-2.5 py-1.5 text-xs"
          >
            <LayoutTemplate className="h-3.5 w-3.5" />
            Auto Layout
          </button>
          {canWrite ? (
            <button
              type="button"
              disabled={saveMutation.isPending || !validation.valid}
              onClick={() => saveMutation.mutate()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-elevated)] px-3 py-1.5 text-xs font-medium hover:border-indigo-500 disabled:opacity-50"
            >
              <Save className="h-3.5 w-3.5" />
              {saveMutation.isPending ? 'Saving...' : 'Save Draft'}
            </button>
          ) : null}
          {canPublish ? (
            <button
              type="button"
              disabled={publishMutation.isPending || !validation.valid}
              onClick={() => publishMutation.mutate()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
            >
              <UploadCloud className="h-3.5 w-3.5" />
              {publishMutation.isPending ? 'Publishing...' : 'Publish'}
            </button>
          ) : null}
          {workflowId && canRun && !versionId ? (
            <button
              type="button"
              disabled={runMutation.isPending}
              onClick={() => runMutation.mutate()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-green-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-green-500"
            >
              <Play className="h-3.5 w-3.5" />
              Run
            </button>
          ) : null}
        </div>
      </div>

      {/* Conflict or Validation Banner */}
      {conflict409 ? (
        <div
          className="flex items-center justify-between rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-2 text-xs text-red-400"
          role="alert"
        >
          <span>
            Optimistic concurrency conflict (HTTP 409): another user updated
            this workflow.
          </span>
          <button
            type="button"
            onClick={onReloadRequest}
            className="rounded bg-red-600 px-2.5 py-1 font-medium text-white"
          >
            Reload Latest Draft
          </button>
        </div>
      ) : !validation.valid ? (
        <div
          className="flex items-center gap-2 rounded-lg border border-amber-500/40 bg-amber-500/10 px-4 py-2 text-xs text-amber-400"
          role="alert"
        >
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span>{validation.errors[0]}</span>
        </div>
      ) : null}

      {/* Three-Panel Editor */}
      <div className="grid min-h-0 flex-1 grid-cols-1 gap-3 lg:grid-cols-12">
        {/* Left Panel — Task Library */}
        <aside className="flex min-h-0 flex-col rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-3 lg:col-span-3">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--tfx-text-muted)]">
            Task Library
          </h2>
          <div className="relative mt-2">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--tfx-text-muted)]" />
            <input
              type="search"
              value={taskSearch}
              onChange={(e) => setTaskSearch(e.target.value)}
              placeholder="Filter registered tasks..."
              aria-label="Filter registered tasks"
              className="w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] py-1.5 pl-8 pr-2.5 text-xs focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div className="mt-3 flex-1 space-y-4 overflow-y-auto pr-1">
            {groupedTasks.map(([category, items]) => (
              <div key={category}>
                <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-indigo-400">
                  {category}
                </div>
                <div className="space-y-1.5">
                  {items.map((item) => (
                    <div
                      key={item.task_type}
                      draggable={canWrite}
                      onDragStart={(e) => {
                        e.dataTransfer.setData(
                          'application/taskflowx-task',
                          JSON.stringify(item),
                        );
                        e.dataTransfer.effectAllowed = 'move';
                      }}
                      className="group flex items-center justify-between gap-2 rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] p-2.5 text-xs hover:border-indigo-500/50"
                    >
                      <div className="min-w-0">
                        <div className="truncate font-mono font-medium text-[var(--tfx-text-primary)]">
                          {item.task_type}
                        </div>
                        <div className="truncate text-[11px] text-[var(--tfx-text-muted)]">
                          {item.execution_mode} · {item.default_timeout_seconds}
                          s
                        </div>
                      </div>
                      {canWrite ? (
                        <button
                          type="button"
                          onClick={() => addTaskNode(item)}
                          className="rounded-md bg-indigo-600/15 p-1 text-indigo-400 hover:bg-indigo-600 hover:text-white"
                          aria-label={`Add ${item.task_type}`}
                          title="Add to canvas"
                        >
                          <Plus className="h-3.5 w-3.5" />
                        </button>
                      ) : null}
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </aside>

        {/* Center Panel — React Flow Canvas */}
        <section
          className="relative min-h-[380px] overflow-hidden rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] lg:col-span-6"
          aria-label="Workflow DAG Canvas"
        >
          <ReactFlow
            nodes={nodes}
            edges={edges}
            nodeTypes={NODE_TYPES}
            onNodesChange={canWrite ? onNodesChange : undefined}
            onEdgesChange={canWrite ? onEdgesChange : undefined}
            onNodeDragStop={canWrite ? () => setDirty(true) : undefined}
            onNodesDelete={canWrite ? () => setDirty(true) : undefined}
            onEdgesDelete={canWrite ? () => setDirty(true) : undefined}
            onConnect={onConnect}
            onDragOver={onDragOver}
            onDrop={onDrop}
            onNodeClick={(_, node) => selectNode(node.id)}
            fitView
            nodesDraggable={canWrite}
            nodesConnectable={canWrite}
            elementsSelectable
          >
            <Background gap={18} size={1} />
            <Controls />
            <MiniMap pannable zoomable />
          </ReactFlow>
        </section>

        {/* Right Panel — Task Configuration */}
        <aside className="flex min-h-0 flex-col rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-3.5 lg:col-span-3">
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--tfx-text-muted)]">
              Inspector
            </h2>
            {selectedConfig && canWrite ? (
              <div className="flex gap-1">
                <button
                  type="button"
                  onClick={handleDuplicateSelected}
                  className="rounded p-1 text-[var(--tfx-text-muted)] hover:bg-[var(--tfx-bg-elevated)] hover:text-[var(--tfx-text-primary)]"
                  title="Duplicate node"
                  aria-label="Duplicate selected node"
                >
                  <Copy className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  onClick={handleDeleteSelected}
                  className="rounded p-1 text-[var(--tfx-text-muted)] hover:bg-red-500/10 hover:text-red-400"
                  title="Delete node"
                  aria-label="Delete selected node"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ) : null}
          </div>

          {!selectedConfig ? (
            <div className="mt-4 space-y-3 text-xs text-[var(--tfx-text-secondary)]">
              <p>
                Select a node on the canvas to configure its parameters,
                retries, and timeout.
              </p>
              <div>
                <label className="block font-medium">
                  Workflow Description
                </label>
                <textarea
                  rows={3}
                  disabled={!canWrite}
                  value={wfDesc}
                  onChange={(e) => {
                    setWfDesc(e.target.value);
                    setDirty(true);
                  }}
                  className="mt-1 w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] p-2 text-xs"
                />
              </div>
            </div>
          ) : (
            <div className="mt-3 flex-1 space-y-3 overflow-y-auto pr-1 text-xs">
              <div>
                <label className="block text-[11px] text-[var(--tfx-text-muted)]">
                  Node Key
                </label>
                <input
                  disabled
                  value={selectedConfig.node_key}
                  className="mt-1 w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-2.5 py-1.5 font-mono opacity-75"
                />
              </div>

              <div>
                <label className="block text-[11px] text-[var(--tfx-text-muted)]">
                  Display Name
                </label>
                <input
                  disabled={!canWrite}
                  value={selectedConfig.display_name}
                  onChange={(e) =>
                    updateSelectedField({ display_name: e.target.value })
                  }
                  className="mt-1 w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-2.5 py-1.5"
                />
              </div>

              <div>
                <label className="block text-[11px] text-[var(--tfx-text-muted)]">
                  Task Type
                </label>
                <div className="mt-1 rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-2.5 py-1.5 font-mono text-indigo-400">
                  {selectedConfig.task_type}
                </div>
                {selectedTaskMeta?.description ? (
                  <p className="mt-1 text-[11px] text-[var(--tfx-text-muted)]">
                    {selectedTaskMeta.description}
                  </p>
                ) : null}
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-[11px] text-[var(--tfx-text-muted)]">
                    Priority
                  </label>
                  <select
                    disabled={!canWrite}
                    value={selectedConfig.priority}
                    onChange={(e) =>
                      updateSelectedField({
                        priority: e.target.value as TaskPriority,
                      })
                    }
                    className="mt-1 w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-2 py-1.5"
                  >
                    <option value="CRITICAL">CRITICAL</option>
                    <option value="HIGH">HIGH</option>
                    <option value="NORMAL">NORMAL</option>
                    <option value="LOW">LOW</option>
                  </select>
                </div>

                <div>
                  <label className="block text-[11px] text-[var(--tfx-text-muted)]">
                    Timeout (s)
                  </label>
                  <input
                    type="number"
                    min={1}
                    max={86400}
                    disabled={!canWrite}
                    value={selectedConfig.timeout_seconds}
                    onChange={(e) =>
                      updateSelectedField({
                        timeout_seconds: Number(e.target.value) || 60,
                      })
                    }
                    className="mt-1 w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-2 py-1.5"
                  />
                </div>

                <div>
                  <label className="block text-[11px] text-[var(--tfx-text-muted)]">
                    Max Attempts
                  </label>
                  <input
                    type="number"
                    min={1}
                    max={20}
                    disabled={!canWrite}
                    value={selectedConfig.max_attempts}
                    onChange={(e) =>
                      updateSelectedField({
                        max_attempts: Number(e.target.value) || 1,
                      })
                    }
                    className="mt-1 w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-2 py-1.5"
                  />
                </div>

                <div>
                  <label className="block text-[11px] text-[var(--tfx-text-muted)]">
                    Backoff (s)
                  </label>
                  <input
                    type="number"
                    min={0}
                    max={3600}
                    disabled={!canWrite}
                    value={selectedConfig.retry_backoff_seconds}
                    onChange={(e) =>
                      updateSelectedField({
                        retry_backoff_seconds: Number(e.target.value) || 0,
                      })
                    }
                    className="mt-1 w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-2 py-1.5"
                  />
                </div>
              </div>

              {selectedTaskMeta?.input_schema?.properties ? (
                <div className="space-y-2 border-t border-[var(--tfx-border-subtle)] pt-2">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-[var(--tfx-text-muted)]">
                    Parameters
                  </div>
                  {Object.entries(selectedTaskMeta.input_schema.properties).map(
                    ([key, prop]) => {
                      const val = selectedConfig.config[key];
                      if (prop.type === 'integer' || prop.type === 'number') {
                        return (
                          <div key={key}>
                            <label className="block text-[11px] text-[var(--tfx-text-secondary)]">
                              {prop.title ?? key}
                            </label>
                            <input
                              type="number"
                              disabled={!canWrite}
                              value={typeof val === 'number' ? val : ''}
                              onChange={(e) => {
                                const nextCfg = {
                                  ...selectedConfig.config,
                                  [key]:
                                    e.target.value === ''
                                      ? undefined
                                      : Number(e.target.value),
                                };
                                updateSelectedField({ config: nextCfg });
                                setConfigJsonText(
                                  JSON.stringify(nextCfg, null, 2),
                                );
                              }}
                              className="mt-1 w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-2.5 py-1.5"
                            />
                          </div>
                        );
                      }
                      if (prop.type === 'boolean') {
                        return (
                          <label
                            key={key}
                            className="flex items-center gap-2 text-xs"
                          >
                            <input
                              type="checkbox"
                              disabled={!canWrite}
                              checked={Boolean(val)}
                              onChange={(e) => {
                                const nextCfg = {
                                  ...selectedConfig.config,
                                  [key]: e.target.checked,
                                };
                                updateSelectedField({ config: nextCfg });
                                setConfigJsonText(
                                  JSON.stringify(nextCfg, null, 2),
                                );
                              }}
                            />
                            <span>{prop.title ?? key}</span>
                          </label>
                        );
                      }
                      return null;
                    },
                  )}
                </div>
              ) : null}

              <div>
                <label className="block text-[11px] text-[var(--tfx-text-muted)]">
                  Config JSON
                </label>
                <textarea
                  rows={5}
                  disabled={!canWrite}
                  value={configJsonText}
                  onChange={(e) => {
                    setConfigJsonText(e.target.value);
                    try {
                      const parsed = JSON.parse(e.target.value) as Record<
                        string,
                        unknown
                      >;
                      if (
                        typeof parsed !== 'object' ||
                        parsed === null ||
                        Array.isArray(parsed)
                      ) {
                        setConfigJsonError('Config must be a JSON object');
                        return;
                      }
                      setConfigJsonError(null);
                      updateSelectedField({ config: parsed });
                    } catch {
                      setConfigJsonError('Invalid JSON syntax');
                    }
                  }}
                  className="mt-1 w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] p-2 font-mono text-[11px]"
                />
                {configJsonError ? (
                  <p className="mt-1 text-[11px] text-red-400">
                    {configJsonError}
                  </p>
                ) : null}
              </div>

              {selectedTaskMeta?.output_schema?.properties ? (
                <div className="border-t border-[var(--tfx-border-subtle)] pt-2">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-[var(--tfx-text-muted)]">
                    Output Contract
                  </div>
                  <div className="mt-1 flex flex-wrap gap-1">
                    {Object.keys(selectedTaskMeta.output_schema.properties).map(
                      (field) => (
                        <span
                          key={field}
                          className="rounded bg-[var(--tfx-bg-base)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--tfx-text-secondary)]"
                        >
                          {field}
                        </span>
                      ),
                    )}
                  </div>
                </div>
              ) : null}
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}

export default function WorkflowBuilderPage() {
  const { workflowId } = useParams<{ workflowId?: string }>();
  const [searchParams] = useSearchParams();
  const versionId = searchParams.get('version');
  const [reloadNonce, setReloadNonce] = useState(0);

  const taskTypesQuery = useQuery({
    queryKey: ['task-types'],
    queryFn: workflowsApi.listTaskTypes,
    staleTime: 60_000,
  });

  const workflowQuery = useQuery({
    queryKey: ['workflow', workflowId],
    queryFn: () => workflowsApi.get(workflowId!),
    enabled: Boolean(workflowId),
  });

  const versionQuery = useQuery({
    queryKey: ['workflow-version', workflowId, versionId],
    queryFn: () => workflowsApi.getVersion(workflowId!, versionId!),
    enabled: Boolean(workflowId && versionId),
  });

  if (
    workflowId &&
    (workflowQuery.isLoading || (versionId && versionQuery.isLoading))
  ) {
    return (
      <div className="h-[600px] animate-pulse rounded-xl bg-[var(--tfx-bg-surface)]" />
    );
  }

  const wf = workflowQuery.data;
  const ver = versionQuery.data;
  const canvasKey = `${workflowId ?? 'new'}:${versionId ?? 'draft'}:${wf?.lock_version ?? 0}:${reloadNonce}`;

  return (
    <ReactFlowProvider>
      <WorkflowBuilderCanvas
        key={canvasKey}
        workflowId={workflowId}
        versionId={versionId}
        initialName={
          ver && wf
            ? `${wf.name} (v${ver.version_number} Read-Only)`
            : wf
              ? wf.name
              : 'New DAG Workflow'
        }
        initialDesc={wf?.description ?? ''}
        initialLockVersion={wf?.lock_version ?? 1}
        initialDag={ver ? ver.definition_snapshot : wf?.draft_definition}
        taskTypes={taskTypesQuery.data ?? []}
        onReloadRequest={() => {
          void workflowQuery.refetch().then(() => setReloadNonce((n) => n + 1));
        }}
      />
    </ReactFlowProvider>
  );
}
