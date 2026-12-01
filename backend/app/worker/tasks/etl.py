"""ETL demo task handlers: generate, validate, transform, aggregate_store, generate_report."""

from __future__ import annotations

import asyncio
import hashlib
from typing import Any

from pydantic import BaseModel, Field

from app.worker.registry import RegisteredTask, TaskContext, TaskRegistry


class GenerateDataInput(BaseModel):
    record_count: int = Field(default=25, ge=1, le=500)
    seed: str = Field(default="taskflowx", min_length=1, max_length=64)


class GenerateDataOutput(BaseModel):
    records: list[dict[str, Any]]
    count: int
    checksum: str


class ValidateRecordsInput(BaseModel):
    min_value: int = Field(default=0, ge=0, le=100000)


class ValidateRecordsOutput(BaseModel):
    valid_records: list[dict[str, Any]]
    valid_count: int
    rejected_count: int


class TransformRecordsInput(BaseModel):
    multiplier: int = Field(default=2, ge=1, le=100)


class TransformRecordsOutput(BaseModel):
    transformed_records: list[dict[str, Any]]
    transformed_count: int


class AggregateStoreInput(BaseModel):
    target_bucket: str = Field(default="demo_warehouse", min_length=1, max_length=64)


class AggregateStoreOutput(BaseModel):
    bucket: str
    idempotency_key: str
    total_records: int
    total_value: int
    average_value: float


class GenerateReportInput(BaseModel):
    title: str = Field(default="ETL Execution Summary", min_length=1, max_length=120)


class GenerateReportOutput(BaseModel):
    title: str
    summary: str
    total_records: int
    total_value: int
    average_value: float


async def handle_generate_data(params: BaseModel, ctx: TaskContext) -> GenerateDataOutput:
    assert isinstance(params, GenerateDataInput)
    await asyncio.sleep(0.02)
    records = [
        {"id": i + 1, "value": (i + 1) * 10, "tag": f"{params.seed}-{i % 3}"}
        for i in range(params.record_count)
    ]
    digest = hashlib.sha256(f"{params.seed}:{params.record_count}".encode()).hexdigest()[:16]
    return GenerateDataOutput(records=records, count=len(records), checksum=digest)


async def handle_validate_records(params: BaseModel, ctx: TaskContext) -> ValidateRecordsOutput:
    assert isinstance(params, ValidateRecordsInput)
    await asyncio.sleep(0.05)
    source = _find_records(ctx.upstream_results)
    valid = [r for r in source if int(r.get("value", 0)) >= params.min_value]
    return ValidateRecordsOutput(
        valid_records=valid, valid_count=len(valid), rejected_count=len(source) - len(valid)
    )


async def handle_transform_records(params: BaseModel, ctx: TaskContext) -> TransformRecordsOutput:
    assert isinstance(params, TransformRecordsInput)
    await asyncio.sleep(0.05)
    source = _find_records(ctx.upstream_results)
    transformed = [
        {"id": r["id"], "value": int(r["value"]) * params.multiplier, "tag": str(r["tag"]).upper()}
        for r in source
    ]
    return TransformRecordsOutput(
        transformed_records=transformed, transformed_count=len(transformed)
    )


async def handle_aggregate_store(params: BaseModel, ctx: TaskContext) -> AggregateStoreOutput:
    assert isinstance(params, AggregateStoreInput)
    await asyncio.sleep(0.02)
    transformed: list[dict[str, Any]] = []
    valid_count = 0
    for res in ctx.upstream_results.values():
        if "transformed_records" in res:
            transformed = list(res["transformed_records"])
        if "valid_count" in res:
            valid_count = int(res["valid_count"])
    total_records = len(transformed) if transformed else valid_count
    total_value = sum(int(r.get("value", 0)) for r in transformed)
    avg = round(total_value / total_records, 2) if total_records > 0 else 0.0
    return AggregateStoreOutput(
        bucket=params.target_bucket,
        idempotency_key=ctx.execution_idempotency_key,
        total_records=total_records,
        total_value=total_value,
        average_value=avg,
    )


async def handle_generate_report(params: BaseModel, ctx: TaskContext) -> GenerateReportOutput:
    assert isinstance(params, GenerateReportInput)
    await asyncio.sleep(0.01)
    total_records = 0
    total_value = 0
    average_value = 0.0
    for res in ctx.upstream_results.values():
        if "total_records" in res:
            total_records = int(res["total_records"])
            total_value = int(res.get("total_value", 0))
            average_value = float(res.get("average_value", 0.0))
            break
    summary = (
        f"{params.title}: processed {total_records} records, "
        f"total_value={total_value}, avg={average_value}"
    )
    return GenerateReportOutput(
        title=params.title,
        summary=summary,
        total_records=total_records,
        total_value=total_value,
        average_value=average_value,
    )


def _find_records(upstream_results: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    for res in upstream_results.values():
        if "records" in res:
            return list(res["records"])
    return []


def register_etl_tasks(registry: TaskRegistry) -> None:
    registry.register(
        RegisteredTask(
            task_type="demo.generate_records",
            input_schema=GenerateDataInput,
            output_schema=GenerateDataOutput,
            execution_mode="async",
            default_timeout_seconds=60,
            retryable=True,
            required_dependencies=(),
            handler=handle_generate_data,
        ),
        aliases=("generate_data", "demo.extract"),
    )
    registry.register(
        RegisteredTask(
            task_type="demo.validate_records",
            input_schema=ValidateRecordsInput,
            output_schema=ValidateRecordsOutput,
            execution_mode="async",
            default_timeout_seconds=60,
            retryable=True,
            required_dependencies=(),
            handler=handle_validate_records,
        ),
        aliases=("validate_records",),
    )
    registry.register(
        RegisteredTask(
            task_type="demo.transform_records",
            input_schema=TransformRecordsInput,
            output_schema=TransformRecordsOutput,
            execution_mode="async",
            default_timeout_seconds=60,
            retryable=True,
            required_dependencies=(),
            handler=handle_transform_records,
        ),
        aliases=("transform_records", "demo.transform"),
    )
    registry.register(
        RegisteredTask(
            task_type="demo.aggregate_store",
            input_schema=AggregateStoreInput,
            output_schema=AggregateStoreOutput,
            execution_mode="async",
            default_timeout_seconds=60,
            retryable=True,
            required_dependencies=(),
            handler=handle_aggregate_store,
        ),
        aliases=("aggregate_store", "demo.load", "demo.store"),
    )
    registry.register(
        RegisteredTask(
            task_type="demo.generate_report",
            input_schema=GenerateReportInput,
            output_schema=GenerateReportOutput,
            execution_mode="async",
            default_timeout_seconds=60,
            retryable=True,
            required_dependencies=(),
            handler=handle_generate_report,
        ),
        aliases=("generate_report",),
    )
