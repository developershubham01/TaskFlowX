"""Unit tests for Phase 06 DAG, state machines, priority aging, cron DST/misfire, and retries."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from app.db.models import (
    MisfirePolicy,
    TaskPriority,
    TaskRun,
    TaskRunState,
    WorkflowRun,
    WorkflowRunState,
    WorkflowSchedule,
)
from app.scheduler.cron import CronScheduler, next_occurrence_utc
from app.scheduler.dag import DagGraph, DagValidationError
from app.scheduler.retry import (
    compute_next_retry_at,
    compute_retry_delay_seconds,
    is_retry_eligible,
)
from app.scheduler.service import effective_priority_key
from app.scheduler.state_machine import (
    InvalidStateTransitionError,
    compute_aggregated_workflow_state,
    transition_task_state,
)
from app.schemas.run import ScheduleCreateRequest
from app.schemas.workflow import TaskEdgeInput, TaskNodeInput, WorkflowDagDefinition


def _node(key: str, priority: TaskPriority = TaskPriority.NORMAL) -> TaskNodeInput:
    return TaskNodeInput(
        node_key=key, display_name=key.upper(), task_type="demo.task", priority=priority
    )


def test_linear_and_diamond_and_parallel_and_multi_root_dags() -> None:
    # Linear: a -> b -> c
    linear = DagGraph.from_definition(
        WorkflowDagDefinition(
            nodes=[_node("a"), _node("b"), _node("c")],
            edges=[
                TaskEdgeInput(upstream_node_key="a", downstream_node_key="b"),
                TaskEdgeInput(upstream_node_key="b", downstream_node_key="c"),
            ],
        )
    )
    assert linear.topo_order == ("a", "b", "c")
    assert linear.execution_layers() == [["a"], ["b"], ["c"]]

    # Diamond: a -> {b, c} -> d
    diamond = DagGraph.from_definition(
        WorkflowDagDefinition(
            nodes=[_node("a"), _node("b"), _node("c"), _node("d")],
            edges=[
                TaskEdgeInput(upstream_node_key="a", downstream_node_key="b"),
                TaskEdgeInput(upstream_node_key="a", downstream_node_key="c"),
                TaskEdgeInput(upstream_node_key="b", downstream_node_key="d"),
                TaskEdgeInput(upstream_node_key="c", downstream_node_key="d"),
            ],
        )
    )
    assert diamond.root_nodes() == ["a"]
    assert diamond.execution_layers() == [["a"], ["b", "c"], ["d"]]
    # Join requires BOTH b and c succeeded
    assert diamond.eligible_tasks({"b", "c", "d"}, {"a"}) == ["b", "c"]
    assert diamond.eligible_tasks({"d"}, {"a", "b"}) == []
    assert diamond.eligible_tasks({"d"}, {"a", "b", "c"}) == ["d"]

    # Disconnected + multi-root + parallel
    disconnected = DagGraph.from_definition(
        WorkflowDagDefinition(
            nodes=[_node("r1"), _node("c1"), _node("r2"), _node("c2")],
            edges=[
                TaskEdgeInput(upstream_node_key="r1", downstream_node_key="c1"),
                TaskEdgeInput(upstream_node_key="r2", downstream_node_key="c2"),
            ],
        )
    )
    assert disconnected.root_nodes() == ["r1", "r2"]
    assert len(disconnected.disconnected_components()) == 2
    # Failure in r1 skips c1, but r2 -> c2 remains eligible
    assert disconnected.unresolvable_tasks({"c1", "c2"}, {"r1"}) == ["c1"]
    assert disconnected.eligible_tasks({"c2"}, {"r2"}) == ["c2"]


def test_dag_rejects_cycles_and_duplicates() -> None:
    with pytest.raises(DagValidationError, match="cycle"):
        DagGraph._build(
            [_node("a"), _node("b")],
            [("a", "b"), ("b", "a")],
        )
    with pytest.raises(DagValidationError, match="Duplicate edge"):
        DagGraph._build(
            [_node("a"), _node("b")],
            [("a", "b"), ("a", "b")],
        )


def test_task_state_machine_and_terminal_protection() -> None:
    tr = TaskRun(
        workspace_id=uuid.uuid4(),
        workflow_run_id=uuid.uuid4(),
        task_definition_id=uuid.uuid4(),
        node_key="a",
        execution_key="k1",
        state=TaskRunState.PENDING,
    )
    with pytest.raises(InvalidStateTransitionError):
        transition_task_state(tr, TaskRunState.SUCCEEDED)

    transition_task_state(tr, TaskRunState.QUEUED)
    transition_task_state(tr, TaskRunState.RUNNING)
    transition_task_state(tr, TaskRunState.SUCCEEDED)

    with pytest.raises(InvalidStateTransitionError):
        transition_task_state(tr, TaskRunState.FAILED)


def test_priority_fifo_and_starvation_aging() -> None:
    now = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    t_crit = TaskRun(priority=TaskPriority.CRITICAL, created_at=now)
    t_high = TaskRun(priority=TaskPriority.HIGH, created_at=now)
    t_norm_old = TaskRun(priority=TaskPriority.NORMAL, created_at=now - timedelta(seconds=10))
    t_norm_new = TaskRun(priority=TaskPriority.NORMAL, created_at=now)
    t_low_starved = TaskRun(priority=TaskPriority.LOW, created_at=now - timedelta(seconds=500))

    # Without aging: CRITICAL < HIGH < NORMAL(old) < NORMAL(new)
    ordered = sorted(
        [t_norm_new, t_high, t_norm_old, t_crit],
        key=lambda t: effective_priority_key(t, now, aging_seconds=120),
    )
    assert ordered == [t_crit, t_high, t_norm_old, t_norm_new]

    # With aging_seconds=120, a 500s-old LOW task gets +4 boost -> rank 0 (beats newer HIGH!)
    aged_order = sorted(
        [t_high, t_low_starved],
        key=lambda t: effective_priority_key(t, now, aging_seconds=120),
    )
    assert aged_order == [t_low_starved, t_high]


def test_cron_dst_and_misfire_policies() -> None:
    # Invalid cron rejected by schema
    with pytest.raises(ValidationError):
        ScheduleCreateRequest(name="bad", cron_expression="99 99 * * *", timezone="UTC")

    # Spring-forward DST in America/New_York (2026-03-08 02:30 does not exist -> skipped)
    before_gap = datetime(2026, 3, 8, 6, 30, tzinfo=UTC)  # 01:30 EST
    nxt = next_occurrence_utc("30 2 * * *", "America/New_York", before_gap)
    assert nxt > before_gap
    local_nxt = nxt.astimezone(ZoneInfo("America/New_York"))
    assert local_nxt.hour != 2  # Nonexistent 02:30 EST is skipped!

    # Misfire policies: 3 missed slots (10:00, 10:05, 10:10) at now=10:12
    now = datetime(2026, 12, 1, 10, 12, tzinfo=UTC)
    sched = WorkflowSchedule(
        workspace_id=uuid.uuid4(),
        workflow_id=uuid.uuid4(),
        workflow_version_id=uuid.uuid4(),
        name="every-5m",
        cron_expression="*/5 * * * *",
        timezone="UTC",
        enabled=True,
        next_fire_at=datetime(2026, 12, 1, 10, 0, tzinfo=UTC),
        misfire_policy=MisfirePolicy.CATCH_UP,
    )
    cron_eval = CronScheduler(clock=lambda: now, max_catch_up=2)
    occs, next_fire = cron_eval.evaluate_due_occurrences(sched)
    assert len(occs) == 2
    assert next_fire == datetime(2026, 12, 1, 10, 15, tzinfo=UTC)

    sched.misfire_policy = MisfirePolicy.FIRE_ONCE
    occs_once, _ = cron_eval.evaluate_due_occurrences(sched)
    assert occs_once == [datetime(2026, 12, 1, 10, 10, tzinfo=UTC)]

    sched.misfire_policy = MisfirePolicy.SKIP
    occs_skip, _ = cron_eval.evaluate_due_occurrences(sched)
    assert occs_skip == []


def test_retry_backoff_exhaustion_and_non_retryable() -> None:
    d1 = compute_retry_delay_seconds(1, 5, jitter_ratio=0.0)
    d2 = compute_retry_delay_seconds(2, 5, jitter_ratio=0.0)
    d_cap = compute_retry_delay_seconds(10, 5, max_delay_seconds=60.0, jitter_ratio=0.0)
    assert d1 == 5.0
    assert d2 == 10.0
    assert d_cap == 60.0

    tr = TaskRun(
        state=TaskRunState.RETRY_WAIT,
        attempt_count=1,
        max_attempts=3,
        retry_backoff_seconds=5,
        non_retryable=False,
    )
    assert is_retry_eligible(tr) is True
    fixed_now = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    retry_at = compute_next_retry_at(tr, now=fixed_now, jitter_ratio=0.0)
    assert retry_at == fixed_now + timedelta(seconds=5)

    tr.attempt_count = 3
    assert is_retry_eligible(tr) is False

    tr.attempt_count = 1
    tr.non_retryable = True
    assert is_retry_eligible(tr) is False

    tr.non_retryable = False
    tr.state = TaskRunState.SUCCEEDED
    assert is_retry_eligible(tr) is False


def test_workflow_aggregation_logic() -> None:
    run = WorkflowRun(state=WorkflowRunState.RUNNING)
    t1 = TaskRun(state=TaskRunState.SUCCEEDED)
    t2 = TaskRun(state=TaskRunState.FAILED)
    t3 = TaskRun(state=TaskRunState.SKIPPED)
    assert compute_aggregated_workflow_state(run, [t1, t2, t3]) == WorkflowRunState.FAILED
    assert compute_aggregated_workflow_state(run, [t1]) == WorkflowRunState.SUCCEEDED
