import { describe, expect, it } from 'vitest';
import { autoLayoutDag, validateDagClient } from '../lib/dag';
import type { TaskNodeInput } from '../types/api';

const makeNode = (
  node_key: string,
  display_name = node_key,
): TaskNodeInput => ({
  node_key,
  display_name,
  task_type: 'demo.echo',
  priority: 'NORMAL',
  max_attempts: 3,
  timeout_seconds: 60,
  retry_backoff_seconds: 5,
  config: {},
});

describe('DAG validation & auto-layout', () => {
  it('validates a diamond DAG and returns topological order', () => {
    const res = validateDagClient({
      nodes: [makeNode('a'), makeNode('b'), makeNode('c'), makeNode('d')],
      edges: [
        { upstream_node_key: 'a', downstream_node_key: 'b' },
        { upstream_node_key: 'a', downstream_node_key: 'c' },
        { upstream_node_key: 'b', downstream_node_key: 'd' },
        { upstream_node_key: 'c', downstream_node_key: 'd' },
      ],
    });
    expect(res.valid).toBe(true);
    expect(res.errors).toHaveLength(0);
    expect(res.topologicalOrder[0]).toBe('a');
    expect(res.topologicalOrder[3]).toBe('d');
  });

  it('rejects cycles, self-edges, duplicate edges, and invalid node keys', () => {
    const cycleRes = validateDagClient({
      nodes: [makeNode('a'), makeNode('b')],
      edges: [
        { upstream_node_key: 'a', downstream_node_key: 'b' },
        { upstream_node_key: 'b', downstream_node_key: 'a' },
      ],
    });
    expect(cycleRes.valid).toBe(false);
    expect(cycleRes.errors.some((e) => e.includes('Circular dependency'))).toBe(
      true,
    );

    const badRes = validateDagClient({
      nodes: [makeNode('bad key!'), makeNode('a', '')],
      edges: [{ upstream_node_key: 'a', downstream_node_key: 'a' }],
    });
    expect(badRes.valid).toBe(false);
    expect(
      badRes.errors.some((e) => e.includes('Invalid task identifier')),
    ).toBe(true);
    expect(
      badRes.errors.some((e) => e.includes('missing a display name')),
    ).toBe(true);
    expect(badRes.errors.some((e) => e.includes('Self-dependency'))).toBe(true);
  });

  it('computes left-to-right coordinates via dagre', () => {
    const positions = autoLayoutDag(
      [makeNode('start'), makeNode('end')],
      [{ upstream_node_key: 'start', downstream_node_key: 'end' }],
    );
    expect(positions.end.x).toBeGreaterThan(positions.start.x);
  });
});
