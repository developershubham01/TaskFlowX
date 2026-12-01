"""Demo task handlers: sleep_task, deterministic_failure_demo, and generic aliases."""

from __future__ import annotations

import asyncio

from pydantic import BaseModel, Field

from app.worker.registry import (
    NonRetryableTaskError,
    RegisteredTask,
    TaskContext,
    TaskRegistry,
)


class SleepTaskInput(BaseModel):
    seconds: float = Field(default=0.1, ge=0.0, le=30.0)
    label: str = Field(default="ok", max_length=64)


class SleepTaskOutput(BaseModel):
    slept_seconds: float
    worker_id: str
    label: str


class FailureDemoInput(BaseModel):
    fail_until_attempt: int = Field(default=2, ge=0, le=10)
    non_retryable: bool = False
    error_message: str = Field(default="Deterministic demo failure", max_length=200)


class FailureDemoOutput(BaseModel):
    succeeded_on_attempt: int
    worker_id: str


class GenericDemoInput(BaseModel):
    message: str = Field(default="completed", max_length=200)


class GenericDemoOutput(BaseModel):
    status: str
    node_key: str
    worker_id: str


async def handle_sleep_task(params: BaseModel, ctx: TaskContext) -> SleepTaskOutput:
    assert isinstance(params, SleepTaskInput)
    await asyncio.sleep(params.seconds)
    return SleepTaskOutput(
        slept_seconds=params.seconds, worker_id=ctx.worker_id, label=params.label
    )


async def handle_deterministic_failure(params: BaseModel, ctx: TaskContext) -> FailureDemoOutput:
    assert isinstance(params, FailureDemoInput)
    if params.non_retryable:
        raise NonRetryableTaskError(params.error_message)
    if ctx.attempt_number <= params.fail_until_attempt:
        raise RuntimeError(
            f"{params.error_message} (attempt {ctx.attempt_number}/{params.fail_until_attempt})"
        )
    return FailureDemoOutput(succeeded_on_attempt=ctx.attempt_number, worker_id=ctx.worker_id)


async def handle_generic_demo(params: BaseModel, ctx: TaskContext) -> GenericDemoOutput:
    assert isinstance(params, GenericDemoInput)
    await asyncio.sleep(0.01)
    return GenericDemoOutput(status="ok", node_key=ctx.node_key, worker_id=ctx.worker_id)


def register_demo_tasks(registry: TaskRegistry) -> None:
    registry.register(
        RegisteredTask(
            task_type="demo.sleep_task",
            input_schema=SleepTaskInput,
            output_schema=SleepTaskOutput,
            execution_mode="async",
            default_timeout_seconds=30,
            retryable=True,
            required_dependencies=(),
            handler=handle_sleep_task,
        ),
        aliases=("sleep_task",),
    )
    registry.register(
        RegisteredTask(
            task_type="demo.deterministic_failure_demo",
            input_schema=FailureDemoInput,
            output_schema=FailureDemoOutput,
            execution_mode="async",
            default_timeout_seconds=30,
            retryable=True,
            required_dependencies=(),
            handler=handle_deterministic_failure,
        ),
        aliases=("deterministic_failure_demo", "demo.fetch"),
    )
    registry.register(
        RegisteredTask(
            task_type="demo.noop",
            input_schema=GenericDemoInput,
            output_schema=GenericDemoOutput,
            execution_mode="async",
            default_timeout_seconds=30,
            retryable=True,
            required_dependencies=(),
            handler=handle_generic_demo,
        ),
        aliases=(
            "demo.a",
            "demo.b",
            "demo.c",
            "demo.d",
            "demo.ingest",
            "demo.alert",
            "demo.billing",
            "demo.metrics",
            "demo.archive",
            "demo.snapshot",
            "demo.verify",
        ),
    )
