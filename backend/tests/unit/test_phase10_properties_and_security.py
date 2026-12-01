"""Phase 10 property-based (Hypothesis) and security hardening tests."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from app.core.rate_limit import InMemoryRateLimiterBackend, RateLimiter, RateLimitExceededError
from app.core.redaction import sanitize_payload
from app.main import create_app
from app.scheduler.retry import compute_retry_delay_seconds
from app.schemas.workflow import TaskEdgeInput, TaskNodeInput, WorkflowDagDefinition


async def _healthy_probe() -> bool:
    return True


@given(
    attempt=st.integers(min_value=1, max_value=20),
    base=st.integers(min_value=0, max_value=30),
    max_delay=st.floats(min_value=1.0, max_value=300.0, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=50)
def test_retry_delay_is_bounded_and_non_negative(attempt: int, base: int, max_delay: float) -> None:
    delay = compute_retry_delay_seconds(
        attempt_number=attempt,
        base_delay_seconds=base,
        max_delay_seconds=max_delay,
        jitter_ratio=0.0,
    )
    assert delay >= 0.0
    assert delay <= max_delay + 1e-9


@given(
    n_nodes=st.integers(min_value=2, max_value=12),
    seed_edges=st.lists(
        st.tuples(st.integers(min_value=0, max_value=11), st.integers(min_value=0, max_value=11)),
        max_size=20,
    ),
)
@settings(max_examples=40)
def test_acyclic_forward_dag_always_validates(
    n_nodes: int, seed_edges: list[tuple[int, int]]
) -> None:
    nodes = [
        TaskNodeInput(
            node_key=f"n_{i}", display_name=f"Node {i}", task_type="demo.generate_records"
        )
        for i in range(n_nodes)
    ]
    seen: set[tuple[str, str]] = set()
    edges: list[TaskEdgeInput] = []
    for u, v in seed_edges:
        a, b = u % n_nodes, v % n_nodes
        if a < b:
            pair = (f"n_{a}", f"n_{b}")
            if pair not in seen:
                seen.add(pair)
                edges.append(TaskEdgeInput(upstream_node_key=pair[0], downstream_node_key=pair[1]))
    dag = WorkflowDagDefinition(nodes=nodes, edges=edges)
    assert len(dag.nodes) == n_nodes


@given(
    secret_val=st.text(min_size=4, max_size=32),
)
@settings(max_examples=25)
def test_redaction_always_masks_sensitive_keys(secret_val: str) -> None:
    payload: dict[str, Any] = {
        "password": secret_val,
        "access_token": secret_val,
        "nested": {"api_key": secret_val, "safe": "ok"},
    }
    sanitized = sanitize_payload(payload)
    assert sanitized["password"] == "[REDACTED]"
    assert sanitized["access_token"] == "[REDACTED]"
    assert sanitized["nested"]["api_key"] == "[REDACTED]"
    assert sanitized["nested"]["safe"] == "ok"


def test_self_cycle_rejected_by_dag_schema() -> None:
    try:
        WorkflowDagDefinition(
            nodes=[
                TaskNodeInput(node_key="a", display_name="A", task_type="demo.generate_records")
            ],
            edges=[TaskEdgeInput(upstream_node_key="a", downstream_node_key="a")],
        )
    except ValidationError:
        return
    raise AssertionError("Self-referencing edge should have raised ValidationError")


class _BrokenRedisBackend:
    async def increment(self, key: str, window_seconds: int) -> tuple[int, int]:
        raise RuntimeError("Redis connection refused")


async def test_rate_limiter_falls_back_to_memory_when_redis_down() -> None:
    limiter = RateLimiter(
        _BrokenRedisBackend(),  # type: ignore[arg-type]
        max_attempts=2,
        window_seconds=60,
        fallback_backend=InMemoryRateLimiterBackend(),
    )
    await limiter.check("login", "127.0.0.1")
    await limiter.check("login", "127.0.0.1")
    try:
        await limiter.check("login", "127.0.0.1")
    except RateLimitExceededError:
        return
    raise AssertionError("Expected RateLimitExceededError from in-memory fallback")


def test_oversized_request_body_returns_413() -> None:
    app = create_app(
        probes={
            "postgresql": _healthy_probe,
            "rabbitmq": _healthy_probe,
            "redis": _healthy_probe,
        }
    )
    with TestClient(app) as client:
        oversized = "x" * (1_048_576 + 64)
        res = client.post(
            "/api/v1/auth/login",
            content=oversized,
            headers={"Content-Type": "application/json"},
        )
        assert res.status_code == 413
