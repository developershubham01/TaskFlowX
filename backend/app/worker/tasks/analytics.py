"""CPU-bound analytics task handlers executed in a bounded process pool."""

from __future__ import annotations

import statistics

from pydantic import BaseModel, Field

from app.worker.registry import RegisteredTask, TaskContext, TaskRegistry


class CalculateStatsInput(BaseModel):
    values: list[float] = Field(min_length=1, max_length=10000)


class CalculateStatsOutput(BaseModel):
    count: int
    mean: float
    median: float
    stdev: float


def handle_calculate_statistics(params: BaseModel, ctx: TaskContext) -> CalculateStatsOutput:
    """Compute summary statistics synchronously (dispatched to process pool)."""
    assert isinstance(params, CalculateStatsInput)
    vals = params.values
    return CalculateStatsOutput(
        count=len(vals),
        mean=round(statistics.fmean(vals), 4),
        median=round(statistics.median(vals), 4),
        stdev=round(statistics.pstdev(vals), 4) if len(vals) > 1 else 0.0,
    )


def register_analytics_tasks(registry: TaskRegistry) -> None:
    registry.register(
        RegisteredTask(
            task_type="analytics.calculate_statistics",
            input_schema=CalculateStatsInput,
            output_schema=CalculateStatsOutput,
            execution_mode="process",
            default_timeout_seconds=30,
            retryable=True,
            required_dependencies=(),
            handler=handle_calculate_statistics,
        ),
        aliases=("calculate_statistics",),
    )
