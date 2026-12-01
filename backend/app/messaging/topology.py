"""RabbitMQ durable exchange, priority queue, and dead-letter topology."""

from __future__ import annotations

from dataclasses import dataclass

TASKS_EXCHANGE = "taskflowx.tasks"
DLX_EXCHANGE = "taskflowx.dlx"
DLQ_QUEUE = "taskflowx.tasks.dead"
DLQ_ROUTING_KEY = "tasks.dead"


@dataclass(frozen=True, slots=True)
class QueueSpec:
    name: str
    routing_key: str
    weight: int


WORK_QUEUES: tuple[QueueSpec, ...] = (
    QueueSpec(name="taskflowx.tasks.critical", routing_key="tasks.critical", weight=4),
    QueueSpec(name="taskflowx.tasks.high", routing_key="tasks.high", weight=3),
    QueueSpec(name="taskflowx.tasks.normal", routing_key="tasks.normal", weight=2),
    QueueSpec(name="taskflowx.tasks.low", routing_key="tasks.low", weight=1),
)

VALID_ROUTING_KEYS: frozenset[str] = frozenset(q.routing_key for q in WORK_QUEUES)


def weighted_queue_cycle(prefix: str = "taskflowx") -> list[str]:
    """Return a weighted round-robin queue polling sequence (4:3:2:1) preventing starvation."""
    cycle: list[str] = []
    max_weight = max(q.weight for q in WORK_QUEUES)
    for step in range(max_weight):
        for q in WORK_QUEUES:
            if step < q.weight:
                suffix = q.name.removeprefix("taskflowx.")
                cycle.append(f"{prefix}.{suffix}")
    return cycle
