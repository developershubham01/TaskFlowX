"""Unit tests for Phase 07 topology, message contract, task registry, and bounded executor."""

from __future__ import annotations

import uuid
from collections import Counter

import pytest
from pydantic import ValidationError

from app.db.models import TaskPriority
from app.messaging.dispatcher import OutboxDispatchMessage
from app.messaging.topology import weighted_queue_cycle
from app.worker.executor import TaskExecutor
from app.worker.registry import (
    NonRetryableTaskError,
    TaskContext,
    UnknownTaskTypeError,
    get_task_registry,
)


def _ctx(attempt: int = 1, upstream: dict | None = None) -> TaskContext:
    return TaskContext(
        workspace_id=uuid.uuid4(),
        workflow_run_id=uuid.uuid4(),
        task_run_id=uuid.uuid4(),
        attempt_id=uuid.uuid4(),
        attempt_number=attempt,
        node_key="test_node",
        worker_id="unit-worker",
        upstream_results=upstream or {},
        execution_idempotency_key="run:test_node",
    )


def test_weighted_queue_cycle_prevents_low_starvation() -> None:
    cycle = weighted_queue_cycle()
    counts = Counter(cycle)
    assert counts["taskflowx.tasks.critical"] == 4
    assert counts["taskflowx.tasks.high"] == 3
    assert counts["taskflowx.tasks.normal"] == 2
    assert counts["taskflowx.tasks.low"] == 1
    assert len(cycle) == 10


def test_outbox_dispatch_message_validation() -> None:
    valid = OutboxDispatchMessage(
        event_id=uuid.uuid4(),
        event_type="task.dispatch",
        schema_version="1.0",
        workspace_id=uuid.uuid4(),
        workflow_run_id=uuid.uuid4(),
        task_run_id=uuid.uuid4(),
        workflow_version_id=uuid.uuid4(),
        node_key="a",
        task_type="demo.generate_records",
        config={"record_count": 5},
        priority=TaskPriority.HIGH,
        dispatch_attempt=1,
        created_at="2026-12-01T12:00:00+00:00",
    )
    assert valid.dispatch_attempt == 1

    with pytest.raises(ValidationError):
        OutboxDispatchMessage.model_validate({**valid.model_dump(), "schema_version": "2.0"})


def test_task_registry_rejects_unknown_task_type() -> None:
    registry = get_task_registry()
    assert "demo.generate_records" in registry.list_types()
    assert "analytics.calculate_statistics" in registry.list_types()
    with pytest.raises(UnknownTaskTypeError):
        registry.get("arbitrary.eval_python")


async def test_executor_runs_etl_chain_process_pool_timeout_and_failures() -> None:
    registry = get_task_registry()
    executor = TaskExecutor(max_threads=2, max_processes=1)
    try:
        gen_out = await executor.execute(
            registry.get("demo.generate_records"),
            {"record_count": 5, "seed": "unit"},
            _ctx(),
            timeout_seconds=10,
        )
        assert gen_out["count"] == 5

        val_out = await executor.execute(
            registry.get("demo.validate_records"),
            {"min_value": 0},
            _ctx(upstream={"generate_data": gen_out}),
            timeout_seconds=10,
        )
        assert val_out["valid_count"] == 5

        trans_out = await executor.execute(
            registry.get("demo.transform_records"),
            {"multiplier": 2},
            _ctx(upstream={"generate_data": gen_out}),
            timeout_seconds=10,
        )
        assert trans_out["transformed_count"] == 5

        agg_out = await executor.execute(
            registry.get("demo.aggregate_store"),
            {"target_bucket": "b1"},
            _ctx(upstream={"validate_records": val_out, "transform_records": trans_out}),
            timeout_seconds=10,
        )
        assert agg_out["total_records"] == 5
        assert agg_out["total_value"] == 300

        # Process-pool CPU task
        stats_out = await executor.execute(
            registry.get("analytics.calculate_statistics"),
            {"values": [10.0, 20.0, 30.0]},
            _ctx(),
            timeout_seconds=10,
        )
        assert stats_out["mean"] == 20.0

        # Timeout enforcement
        with pytest.raises(TimeoutError):
            await executor.execute(
                registry.get("demo.sleep_task"),
                {"seconds": 2.0},
                _ctx(),
                timeout_seconds=0,  # immediate timeout
            )

        # Non-retryable failure
        with pytest.raises(NonRetryableTaskError):
            await executor.execute(
                registry.get("demo.deterministic_failure_demo"),
                {"non_retryable": True, "error_message": "permanent"},
                _ctx(),
                timeout_seconds=10,
            )
    finally:
        executor.shutdown()
