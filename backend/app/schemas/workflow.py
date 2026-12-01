"""Pydantic schemas for workflow definitions, DAG validation, and versions."""

from __future__ import annotations

import json
import uuid
from collections import deque
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.db.models import TaskPriority


class TaskNodeInput(BaseModel):
    """Single task node within a workflow DAG definition."""

    node_key: str = Field(min_length=1, max_length=100, pattern=r"^[a-zA-Z0-9_-]+$")
    display_name: str = Field(min_length=1, max_length=160)
    task_type: str = Field(min_length=1, max_length=100)
    priority: TaskPriority = TaskPriority.NORMAL
    max_attempts: int = Field(default=3, ge=1, le=20)
    timeout_seconds: int = Field(default=300, ge=1, le=86400)
    retry_backoff_seconds: int = Field(default=5, ge=0, le=3600)
    config: dict[str, Any] = Field(default_factory=dict)
    position: dict[str, float] | None = None

    @field_validator("config")
    @classmethod
    def validate_config_size(cls, value: dict[str, Any]) -> dict[str, Any]:
        encoded = json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        if len(encoded) > 65_536:
            raise ValueError("Task config exceeds maximum allowed size (64 KiB)")
        return value


class TaskEdgeInput(BaseModel):
    """Directed dependency edge from upstream node to downstream node."""

    upstream_node_key: str = Field(min_length=1, max_length=100)
    downstream_node_key: str = Field(min_length=1, max_length=100)


class WorkflowDagDefinition(BaseModel):
    """Validated acyclic task graph."""

    nodes: list[TaskNodeInput] = Field(min_length=1, max_length=200)
    edges: list[TaskEdgeInput] = Field(default_factory=list, max_length=1000)

    @model_validator(mode="after")
    def validate_dag(self) -> WorkflowDagDefinition:
        node_keys = [node.node_key for node in self.nodes]
        if len(node_keys) != len(set(node_keys)):
            raise ValueError("Duplicate node_key values are not allowed in a workflow DAG")

        node_set = set(node_keys)
        in_degree: dict[str, int] = {key: 0 for key in node_keys}
        adjacency: dict[str, list[str]] = {key: [] for key in node_keys}
        seen_edges: set[tuple[str, str]] = set()

        for edge in self.edges:
            if edge.upstream_node_key not in node_set:
                raise ValueError(f"Unknown upstream_node_key: {edge.upstream_node_key}")
            if edge.downstream_node_key not in node_set:
                raise ValueError(f"Unknown downstream_node_key: {edge.downstream_node_key}")
            if edge.upstream_node_key == edge.downstream_node_key:
                raise ValueError(f"Self-dependency detected on node: {edge.upstream_node_key}")
            pair = (edge.upstream_node_key, edge.downstream_node_key)
            if pair in seen_edges:
                raise ValueError(
                    f"Duplicate edge: {edge.upstream_node_key} -> {edge.downstream_node_key}"
                )
            seen_edges.add(pair)
            adjacency[edge.upstream_node_key].append(edge.downstream_node_key)
            in_degree[edge.downstream_node_key] += 1

        # Kahn's topological sort to reject cycles.
        queue = deque(key for key, deg in in_degree.items() if deg == 0)
        visited = 0
        while queue:
            current = queue.popleft()
            visited += 1
            for neighbor in adjacency[current]:
                in_degree[neighbor] -= 1
                if in_degree[neighbor] == 0:
                    queue.append(neighbor)

        if visited != len(node_keys):
            raise ValueError("Workflow DAG contains a cycle")
        return self


class WorkflowCreate(BaseModel):
    """Input payload for creating a workflow (and optionally publishing v1)."""

    workspace_id: uuid.UUID
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    dag_definition: WorkflowDagDefinition
    publish: bool = False
    created_by_user_id: uuid.UUID | None = None


class TaskTypeMetadataRead(BaseModel):
    """Metadata and JSON schemas for an allowlisted task type."""

    task_type: str
    category: str
    description: str
    execution_mode: str
    default_timeout_seconds: int
    retryable: bool
    required_dependencies: list[str]
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]


class TaskDefinitionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workflow_version_id: uuid.UUID
    node_key: str
    display_name: str
    task_type: str
    priority: TaskPriority
    max_attempts: int
    timeout_seconds: int
    retry_backoff_seconds: int
    config: dict[str, Any]
    created_at: datetime


class TaskDependencyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workflow_version_id: uuid.UUID
    upstream_task_id: uuid.UUID
    downstream_task_id: uuid.UUID


class WorkflowVersionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    workflow_id: uuid.UUID
    version_number: int
    dag_definition: dict[str, Any]
    checksum: str
    is_published: bool
    published_at: datetime
    task_definitions: list[TaskDefinitionRead] = Field(default_factory=list)
    task_dependencies: list[TaskDependencyRead] = Field(default_factory=list)


class WorkflowRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    name: str
    description: str | None
    draft_definition: dict[str, Any]
    published_version_id: uuid.UUID | None
    is_active: bool
    lock_version: int
    created_at: datetime
    updated_at: datetime


class WorkflowUpdate(BaseModel):
    """Input payload for updating a workflow draft with optimistic locking."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    dag_definition: WorkflowDagDefinition | None = None
    expected_lock_version: int = Field(ge=1)


class WorkflowPublishRequest(BaseModel):
    """Optional optimistic lock check when publishing a workflow draft."""

    expected_lock_version: int | None = Field(default=None, ge=1)


class WorkflowValidateResponse(BaseModel):
    """Result of validating a workflow's draft DAG."""

    valid: bool
    topological_order: list[str]
    node_count: int
    edge_count: int
