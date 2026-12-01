"""Secure allowlisted task registry with Pydantic input/output contracts."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel


class UnknownTaskTypeError(ValueError):
    """Raised when a task_type is not registered in the allowlist."""


class NonRetryableTaskError(Exception):
    """Raised by a task handler when retrying cannot succeed."""


@dataclass(frozen=True, slots=True)
class TaskContext:
    """Execution context injected into registered task handlers."""

    workspace_id: uuid.UUID
    workflow_run_id: uuid.UUID
    task_run_id: uuid.UUID
    attempt_id: uuid.UUID
    attempt_number: int
    node_key: str
    worker_id: str
    upstream_results: dict[str, dict[str, Any]]
    execution_idempotency_key: str


TaskHandler = Callable[[BaseModel, TaskContext], Awaitable[BaseModel] | BaseModel]


@dataclass(frozen=True, slots=True)
class RegisteredTask:
    task_type: str
    input_schema: type[BaseModel]
    output_schema: type[BaseModel]
    execution_mode: Literal["async", "thread", "process"]
    default_timeout_seconds: int
    retryable: bool
    required_dependencies: tuple[str, ...]
    handler: TaskHandler


class TaskRegistry:
    """In-memory allowlist of registered Python task handlers."""

    def __init__(self) -> None:
        self._tasks: dict[str, RegisteredTask] = {}

    def register(self, spec: RegisteredTask, *, aliases: tuple[str, ...] = ()) -> None:
        self._tasks[spec.task_type] = spec
        for alias in aliases:
            self._tasks[alias] = spec

    def get(self, task_type: str) -> RegisteredTask:
        spec = self._tasks.get(task_type)
        if spec is None:
            raise UnknownTaskTypeError(f"Unregistered task type: {task_type}")
        return spec

    def list_types(self) -> list[str]:
        return sorted(self._tasks.keys())


_DEFAULT_REGISTRY = TaskRegistry()


def get_task_registry() -> TaskRegistry:
    """Return the global allowlisted task registry with all built-in handlers loaded."""
    if not _DEFAULT_REGISTRY.list_types():
        from app.worker.tasks import register_builtin_tasks

        register_builtin_tasks(_DEFAULT_REGISTRY)
    return _DEFAULT_REGISTRY
