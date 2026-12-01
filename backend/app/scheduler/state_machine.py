"""Explicit task and workflow run state machines with terminal-state protection."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from app.db.base import utc_now
from app.db.models import TaskRun, TaskRunState, WorkflowRun, WorkflowRunState


class InvalidStateTransitionError(Exception):
    """Raised when an operation attempts an illegal state transition."""


TERMINAL_TASK_STATES: frozenset[TaskRunState] = frozenset(
    {
        TaskRunState.SUCCEEDED,
        TaskRunState.FAILED,
        TaskRunState.SKIPPED,
        TaskRunState.CANCELLED,
    }
)

TERMINAL_WORKFLOW_STATES: frozenset[WorkflowRunState] = frozenset(
    {
        WorkflowRunState.SUCCEEDED,
        WorkflowRunState.FAILED,
        WorkflowRunState.CANCELLED,
    }
)

VALID_TASK_TRANSITIONS: dict[TaskRunState, frozenset[TaskRunState]] = {
    TaskRunState.PENDING: frozenset(
        {TaskRunState.QUEUED, TaskRunState.SKIPPED, TaskRunState.CANCELLED}
    ),
    TaskRunState.QUEUED: frozenset(
        {TaskRunState.RUNNING, TaskRunState.FAILED, TaskRunState.CANCELLED}
    ),
    TaskRunState.RUNNING: frozenset(
        {
            TaskRunState.SUCCEEDED,
            TaskRunState.RETRY_WAIT,
            TaskRunState.FAILED,
            TaskRunState.CANCELLED,
        }
    ),
    TaskRunState.RETRY_WAIT: frozenset(
        {TaskRunState.QUEUED, TaskRunState.FAILED, TaskRunState.CANCELLED}
    ),
    TaskRunState.SUCCEEDED: frozenset(),
    TaskRunState.FAILED: frozenset(),
    TaskRunState.SKIPPED: frozenset(),
    TaskRunState.CANCELLED: frozenset(),
}

VALID_WORKFLOW_TRANSITIONS: dict[WorkflowRunState, frozenset[WorkflowRunState]] = {
    WorkflowRunState.PENDING: frozenset(
        {
            WorkflowRunState.RUNNING,
            WorkflowRunState.SUCCEEDED,
            WorkflowRunState.FAILED,
            WorkflowRunState.CANCELLED,
        }
    ),
    WorkflowRunState.RUNNING: frozenset(
        {WorkflowRunState.SUCCEEDED, WorkflowRunState.FAILED, WorkflowRunState.CANCELLED}
    ),
    WorkflowRunState.SUCCEEDED: frozenset(),
    WorkflowRunState.FAILED: frozenset(),
    WorkflowRunState.CANCELLED: frozenset(),
}


def transition_task_state(
    task_run: TaskRun,
    target: TaskRunState,
    *,
    now: datetime | None = None,
) -> TaskRun:
    """Validate and apply a task state transition; protects terminal states."""
    if task_run.state == target:
        return task_run
    allowed = VALID_TASK_TRANSITIONS[task_run.state]
    if target not in allowed:
        raise InvalidStateTransitionError(
            f"Illegal TaskRun transition {task_run.state.value} -> {target.value}"
        )
    ts = now or utc_now()
    task_run.state = target
    if target == TaskRunState.RUNNING and task_run.started_at is None:
        task_run.started_at = ts
    if target in TERMINAL_TASK_STATES:
        task_run.finished_at = ts
        task_run.current_lease_token = None
        task_run.lease_expires_at = None
    return task_run


def transition_workflow_state(
    workflow_run: WorkflowRun,
    target: WorkflowRunState,
    *,
    now: datetime | None = None,
) -> WorkflowRun:
    """Validate and apply a workflow run state transition."""
    if workflow_run.state == target:
        return workflow_run
    allowed = VALID_WORKFLOW_TRANSITIONS[workflow_run.state]
    if target not in allowed:
        raise InvalidStateTransitionError(
            f"Illegal WorkflowRun transition {workflow_run.state.value} -> {target.value}"
        )
    ts = now or utc_now()
    workflow_run.state = target
    if target == WorkflowRunState.RUNNING and workflow_run.started_at is None:
        workflow_run.started_at = ts
    if target in TERMINAL_WORKFLOW_STATES:
        workflow_run.finished_at = ts
    return workflow_run


def compute_aggregated_workflow_state(
    workflow_run: WorkflowRun, task_runs: Sequence[TaskRun]
) -> WorkflowRunState:
    """Derive the authoritative WorkflowRunState from its TaskRun states."""
    if workflow_run.state in TERMINAL_WORKFLOW_STATES:
        return workflow_run.state

    if not task_runs:
        return (
            WorkflowRunState.CANCELLED
            if workflow_run.cancel_requested_at is not None
            else WorkflowRunState.SUCCEEDED
        )

    states = {t.state for t in task_runs}
    has_active = bool(
        states
        & {TaskRunState.PENDING, TaskRunState.QUEUED, TaskRunState.RUNNING, TaskRunState.RETRY_WAIT}
    )

    if workflow_run.cancel_requested_at is not None:
        if not (
            states
            & {
                TaskRunState.QUEUED,
                TaskRunState.RUNNING,
                TaskRunState.PENDING,
                TaskRunState.RETRY_WAIT,
            }
        ):
            return WorkflowRunState.CANCELLED
        return (
            WorkflowRunState.RUNNING
            if workflow_run.state == WorkflowRunState.RUNNING
            else WorkflowRunState.PENDING
        )

    if has_active:
        if states & {
            TaskRunState.QUEUED,
            TaskRunState.RUNNING,
            TaskRunState.RETRY_WAIT,
            TaskRunState.SUCCEEDED,
            TaskRunState.FAILED,
            TaskRunState.SKIPPED,
        }:
            return WorkflowRunState.RUNNING
        return WorkflowRunState.PENDING

    if TaskRunState.FAILED in states:
        return WorkflowRunState.FAILED
    if TaskRunState.CANCELLED in states:
        return WorkflowRunState.CANCELLED
    return WorkflowRunState.SUCCEEDED
