"""Custom O(V + E) Directed Acyclic Graph (DAG) execution engine."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Any

from app.schemas.workflow import TaskNodeInput, WorkflowDagDefinition


class DagValidationError(ValueError):
    """Raised when a workflow DAG has cycles, missing nodes, or duplicate edges."""


@dataclass(frozen=True, slots=True)
class DagGraph:
    """Immutable adjacency-list DAG representation for O(V + E) scheduling traversal."""

    nodes: dict[str, TaskNodeInput]
    children: dict[str, tuple[str, ...]]
    parents: dict[str, tuple[str, ...]]
    in_degree: dict[str, int]
    topo_order: tuple[str, ...]

    @classmethod
    def from_definition(cls, definition: WorkflowDagDefinition) -> DagGraph:
        return cls._build(
            definition.nodes,
            [(e.upstream_node_key, e.downstream_node_key) for e in definition.edges],
        )

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> DagGraph:
        definition = WorkflowDagDefinition.model_validate(raw)
        return cls.from_definition(definition)

    @classmethod
    def _build(cls, node_list: list[TaskNodeInput], edge_list: list[tuple[str, str]]) -> DagGraph:
        nodes: dict[str, TaskNodeInput] = {}
        for node in node_list:
            if node.node_key in nodes:
                raise DagValidationError(f"Duplicate node_key: {node.node_key}")
            nodes[node.node_key] = node

        adj: dict[str, list[str]] = {k: [] for k in nodes}
        rev: dict[str, list[str]] = {k: [] for k in nodes}
        in_deg: dict[str, int] = {k: 0 for k in nodes}
        seen_edges: set[tuple[str, str]] = set()

        for up, down in edge_list:
            if up not in nodes:
                raise DagValidationError(f"Unknown upstream node: {up}")
            if down not in nodes:
                raise DagValidationError(f"Unknown downstream node: {down}")
            if up == down:
                raise DagValidationError(f"Self-dependency on node: {up}")
            if (up, down) in seen_edges:
                raise DagValidationError(f"Duplicate edge: {up} -> {down}")
            seen_edges.add((up, down))
            adj[up].append(down)
            rev[down].append(up)
            in_deg[down] += 1

        # Kahn's topological sort O(V + E)
        work_deg = dict(in_deg)
        queue: deque[str] = deque(k for k, d in work_deg.items() if d == 0)
        order: list[str] = []
        while queue:
            current = queue.popleft()
            order.append(current)
            for child in adj[current]:
                work_deg[child] -= 1
                if work_deg[child] == 0:
                    queue.append(child)

        if len(order) != len(nodes):
            raise DagValidationError("Workflow DAG contains a cycle")

        return cls(
            nodes=nodes,
            children={k: tuple(v) for k, v in adj.items()},
            parents={k: tuple(v) for k, v in rev.items()},
            in_degree=in_deg,
            topo_order=tuple(order),
        )

    def root_nodes(self) -> list[str]:
        """Return all nodes with zero upstream dependencies."""
        return [k for k in self.topo_order if self.in_degree[k] == 0]

    def execution_layers(self) -> list[list[str]]:
        """Group nodes into parallel-eligible topological layers in O(V + E)."""
        work_deg = dict(self.in_degree)
        current_layer = [k for k in self.topo_order if work_deg[k] == 0]
        layers: list[list[str]] = []
        while current_layer:
            layers.append(current_layer)
            next_layer: list[str] = []
            for node in current_layer:
                for child in self.children[node]:
                    work_deg[child] -= 1
                    if work_deg[child] == 0:
                        next_layer.append(child)
            current_layer = next_layer
        return layers

    def disconnected_components(self) -> list[set[str]]:
        """Identify independent connected components in the undirected underlying graph."""
        visited: set[str] = set()
        components: list[set[str]] = []
        for start in self.topo_order:
            if start in visited:
                continue
            comp: set[str] = set()
            queue: deque[str] = deque([start])
            visited.add(start)
            while queue:
                cur = queue.popleft()
                comp.add(cur)
                for neighbor in (*self.children[cur], *self.parents[cur]):
                    if neighbor not in visited:
                        visited.add(neighbor)
                        queue.append(neighbor)
            components.append(comp)
        return components

    def eligible_tasks(self, pending_keys: set[str], succeeded_keys: set[str]) -> list[str]:
        """Return pending tasks whose upstream parents have all succeeded (all-success join)."""
        return [
            key
            for key in self.topo_order
            if key in pending_keys and all(p in succeeded_keys for p in self.parents[key])
        ]

    def unresolvable_tasks(
        self, pending_keys: set[str], failed_or_skipped_keys: set[str]
    ) -> list[str]:
        """Return pending tasks that can never succeed due to upstream failure/skip/cancel."""
        blocked: set[str] = set(failed_or_skipped_keys)
        to_skip: list[str] = []
        for key in self.topo_order:
            if any(p in blocked for p in self.parents[key]):
                blocked.add(key)
                if key in pending_keys:
                    to_skip.append(key)
        return to_skip
