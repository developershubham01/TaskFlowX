"""Unit tests for Phase 04 database metadata, password hashing, and DAG validation."""

import pytest
from pydantic import ValidationError

from app.core.security import hash_password, verify_password
from app.db.base import Base
from app.db.models import TaskPriority
from app.schemas.workflow import TaskEdgeInput, TaskNodeInput, WorkflowDagDefinition
from app.services.workflow_service import compute_dag_checksum

EXPECTED_TABLES = {
    "users",
    "roles",
    "workspaces",
    "workspace_memberships",
    "workflows",
    "workflow_versions",
    "task_definitions",
    "task_dependencies",
    "workflow_runs",
    "task_runs",
    "task_attempts",
    "worker_instances",
    "workflow_schedules",
    "task_execution_logs",
    "outbox_events",
    "audit_logs",
    "idempotency_keys",
    "refresh_sessions",
    "scheduler_instances",
    "dead_letter_events",
    "stream_cursors",
    "execution_events",
    "notifications",
}


def test_all_17_domain_tables_registered() -> None:
    assert set(Base.metadata.tables.keys()) == EXPECTED_TABLES


def test_password_hashing_and_verification() -> None:
    encoded = hash_password("correct-horse-battery-staple")
    assert encoded.startswith("scrypt$")
    assert verify_password("correct-horse-battery-staple", encoded) is True
    assert verify_password("wrong-password", encoded) is False
    assert verify_password("anything", "invalid-format") is False
    with pytest.raises(ValueError):
        hash_password("")


def test_dag_validation_accepts_diamond_graph() -> None:
    dag = WorkflowDagDefinition(
        nodes=[
            TaskNodeInput(node_key="a", display_name="A", task_type="demo.a"),
            TaskNodeInput(
                node_key="b", display_name="B", task_type="demo.b", priority=TaskPriority.HIGH
            ),
            TaskNodeInput(node_key="c", display_name="C", task_type="demo.c"),
            TaskNodeInput(node_key="d", display_name="D", task_type="demo.d"),
        ],
        edges=[
            TaskEdgeInput(upstream_node_key="a", downstream_node_key="b"),
            TaskEdgeInput(upstream_node_key="a", downstream_node_key="c"),
            TaskEdgeInput(upstream_node_key="b", downstream_node_key="d"),
            TaskEdgeInput(upstream_node_key="c", downstream_node_key="d"),
        ],
    )
    assert len(dag.nodes) == 4
    assert len(dag.edges) == 4


def test_dag_validation_rejects_cycles_and_invalid_edges() -> None:
    nodes = [
        TaskNodeInput(node_key="a", display_name="A", task_type="demo.a"),
        TaskNodeInput(node_key="b", display_name="B", task_type="demo.b"),
    ]
    with pytest.raises(ValidationError, match="cycle"):
        WorkflowDagDefinition(
            nodes=nodes,
            edges=[
                TaskEdgeInput(upstream_node_key="a", downstream_node_key="b"),
                TaskEdgeInput(upstream_node_key="b", downstream_node_key="a"),
            ],
        )

    with pytest.raises(ValidationError, match="Self-dependency"):
        WorkflowDagDefinition(
            nodes=nodes,
            edges=[TaskEdgeInput(upstream_node_key="a", downstream_node_key="a")],
        )

    with pytest.raises(ValidationError, match="Unknown upstream_node_key"):
        WorkflowDagDefinition(
            nodes=nodes,
            edges=[TaskEdgeInput(upstream_node_key="missing", downstream_node_key="b")],
        )

    with pytest.raises(ValidationError, match="Duplicate node_key"):
        WorkflowDagDefinition(
            nodes=[
                TaskNodeInput(node_key="a", display_name="A1", task_type="demo.a"),
                TaskNodeInput(node_key="a", display_name="A2", task_type="demo.a"),
            ],
            edges=[],
        )


def test_dag_checksum_is_deterministic() -> None:
    d1 = {"nodes": [{"node_key": "a"}], "edges": []}
    d2 = {"edges": [], "nodes": [{"node_key": "a"}]}
    assert compute_dag_checksum(d1) == compute_dag_checksum(d2)
    assert len(compute_dag_checksum(d1)) == 64
