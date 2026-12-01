"""Bounded task executor supporting async, thread, and process-pool execution."""

from __future__ import annotations

import asyncio
import inspect
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from typing import Any

from pydantic import BaseModel

from app.worker.registry import RegisteredTask, TaskContext


def _run_process_task(spec_handler: Any, validated_input: BaseModel, ctx: TaskContext) -> BaseModel:
    result = spec_handler(validated_input, ctx)
    assert isinstance(result, BaseModel)
    return result


class TaskExecutor:
    """Executes allowlisted tasks with Pydantic validation and bounded timeouts."""

    def __init__(self, *, max_threads: int = 4, max_processes: int = 2) -> None:
        self._thread_pool = ThreadPoolExecutor(max_workers=max_threads)
        self._process_pool = ProcessPoolExecutor(max_workers=max_processes)

    async def execute(
        self,
        spec: RegisteredTask,
        raw_input: dict[str, Any],
        ctx: TaskContext,
        *,
        timeout_seconds: int,
    ) -> dict[str, Any]:
        validated_input = spec.input_schema.model_validate(raw_input)

        async def _invoke() -> BaseModel:
            if spec.execution_mode == "async":
                res = spec.handler(validated_input, ctx)
                if inspect.isawaitable(res):
                    out = await res
                else:
                    out = res
                assert isinstance(out, BaseModel)
                return out
            loop = asyncio.get_running_loop()
            if spec.execution_mode == "thread":
                out_t = await loop.run_in_executor(
                    self._thread_pool, spec.handler, validated_input, ctx
                )
                assert isinstance(out_t, BaseModel)
                return out_t
            return await loop.run_in_executor(
                self._process_pool, _run_process_task, spec.handler, validated_input, ctx
            )

        async with asyncio.timeout(timeout_seconds):
            raw_output = await _invoke()

        validated_output = spec.output_schema.model_validate(raw_output.model_dump())
        return validated_output.model_dump(mode="json")

    def shutdown(self) -> None:
        self._thread_pool.shutdown(wait=False, cancel_futures=True)
        self._process_pool.shutdown(wait=False, cancel_futures=True)
