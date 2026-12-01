import dagre from 'dagre';
import type {
  TaskEdgeInput,
  TaskNodeInput,
  WorkflowDagDefinition,
} from '../types/api';

const NODE_KEY_PATTERN = /^[a-zA-Z0-9_-]+$/;

export interface DagValidationResult {
  valid: boolean;
  errors: string[];
  topologicalOrder: string[];
}

export function validateDagClient(
  dag: WorkflowDagDefinition,
): DagValidationResult {
  const errors: string[] = [];

  if (dag.nodes.length === 0) {
    return {
      valid: false,
      errors: ['Workflow must contain at least one task node.'],
      topologicalOrder: [],
    };
  }

  const seenKeys = new Set<string>();
  const inDegree = new Map<string, number>();
  const adjacency = new Map<string, string[]>();

  for (const node of dag.nodes) {
    if (!node.display_name.trim()) {
      errors.push(
        `Task "${node.node_key || 'unnamed'}" is missing a display name.`,
      );
    }
    if (!NODE_KEY_PATTERN.test(node.node_key)) {
      errors.push(
        `Invalid task identifier "${node.node_key}". Use only letters, numbers, underscores, and hyphens.`,
      );
    }
    if (seenKeys.has(node.node_key)) {
      errors.push(`Duplicate task identifier "${node.node_key}".`);
    }
    seenKeys.add(node.node_key);
    inDegree.set(node.node_key, 0);
    adjacency.set(node.node_key, []);

    if (!node.task_type.trim()) {
      errors.push(`Task "${node.node_key}" is missing a task type.`);
    }
  }

  const seenEdges = new Set<string>();
  for (const edge of dag.edges) {
    if (!seenKeys.has(edge.upstream_node_key)) {
      errors.push(
        `Edge references unknown upstream task "${edge.upstream_node_key}".`,
      );
      continue;
    }
    if (!seenKeys.has(edge.downstream_node_key)) {
      errors.push(
        `Edge references unknown downstream task "${edge.downstream_node_key}".`,
      );
      continue;
    }
    if (edge.upstream_node_key === edge.downstream_node_key) {
      errors.push(
        `Self-dependency detected on task "${edge.upstream_node_key}".`,
      );
      continue;
    }
    const edgeKey = `${edge.upstream_node_key}->${edge.downstream_node_key}`;
    if (seenEdges.has(edgeKey)) {
      errors.push(
        `Duplicate dependency ${edge.upstream_node_key} -> ${edge.downstream_node_key}.`,
      );
      continue;
    }
    seenEdges.add(edgeKey);
    adjacency.get(edge.upstream_node_key)!.push(edge.downstream_node_key);
    inDegree.set(
      edge.downstream_node_key,
      (inDegree.get(edge.downstream_node_key) ?? 0) + 1,
    );
  }

  // Kahn's topological sort
  const queue: string[] = [];
  for (const [key, deg] of inDegree.entries()) {
    if (deg === 0) queue.push(key);
  }

  const topologicalOrder: string[] = [];
  while (queue.length > 0) {
    const current = queue.shift()!;
    topologicalOrder.push(current);
    for (const neighbor of adjacency.get(current) ?? []) {
      const nextDeg = (inDegree.get(neighbor) ?? 0) - 1;
      inDegree.set(neighbor, nextDeg);
      if (nextDeg === 0) queue.push(neighbor);
    }
  }

  if (
    topologicalOrder.length !== seenKeys.size &&
    seenKeys.size === dag.nodes.length
  ) {
    errors.push(
      'Circular dependency detected in workflow DAG. Remove cycles before saving.',
    );
  }

  return {
    valid: errors.length === 0,
    errors,
    topologicalOrder,
  };
}

export function autoLayoutDag(
  nodes: TaskNodeInput[],
  edges: TaskEdgeInput[],
  direction: 'LR' | 'TB' = 'LR',
): Record<string, { x: number; y: number }> {
  const g = new dagre.graphlib.Graph();
  g.setDefaultEdgeLabel(() => ({}));
  g.setGraph({
    rankdir: direction,
    nodesep: 50,
    ranksep: 90,
    marginx: 24,
    marginy: 24,
  });

  for (const node of nodes) {
    g.setNode(node.node_key, { width: 220, height: 84 });
  }
  for (const edge of edges) {
    if (edge.upstream_node_key !== edge.downstream_node_key) {
      g.setEdge(edge.upstream_node_key, edge.downstream_node_key);
    }
  }

  dagre.layout(g);

  const positions: Record<string, { x: number; y: number }> = {};
  for (const node of nodes) {
    const pos = g.node(node.node_key);
    if (pos) {
      positions[node.node_key] = {
        x: Math.round(pos.x - 110),
        y: Math.round(pos.y - 42),
      };
    }
  }
  return positions;
}
