"""Workflow definition, validation, and immutable versioning REST endpoints."""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import (
    get_current_user,
    get_db_session,
    require_workspace_permission,
)
from app.core.rbac import Permission
from app.db.models import User
from app.schemas.workflow import (
    TaskTypeMetadataRead,
    WorkflowCreate,
    WorkflowDagDefinition,
    WorkflowPublishRequest,
    WorkflowRead,
    WorkflowUpdate,
    WorkflowValidateResponse,
    WorkflowVersionRead,
)
from app.services.workflow_service import WorkflowService
from app.services.workspace_service import WorkspaceService
from app.worker.registry import get_task_registry

router = APIRouter(prefix="/api/v1", tags=["workflows"])


@router.get("/task-types", response_model=list[TaskTypeMetadataRead])
async def list_task_types(
    _: Annotated[User, Depends(get_current_user)],
) -> list[TaskTypeMetadataRead]:
    """Return all allowlisted registered task types with input/output JSON schemas."""
    registry = get_task_registry()
    seen: set[str] = set()
    items: list[TaskTypeMetadataRead] = []
    for name in registry.list_types():
        spec = registry.get(name)
        if spec.task_type in seen:
            continue
        seen.add(spec.task_type)
        prefix = spec.task_type.split(".", 1)[0] if "." in spec.task_type else "utility"
        doc = (spec.input_schema.__doc__ or spec.handler.__doc__ or "").strip()
        items.append(
            TaskTypeMetadataRead(
                task_type=spec.task_type,
                category=prefix,
                description=doc or f"Registered {spec.task_type} task",
                execution_mode=spec.execution_mode,
                default_timeout_seconds=spec.default_timeout_seconds,
                retryable=spec.retryable,
                required_dependencies=list(spec.required_dependencies),
                input_schema=spec.input_schema.model_json_schema(),
                output_schema=spec.output_schema.model_json_schema(),
            )
        )
    return items


class WorkspaceWorkflowCreateBody(BaseModel):
    """Request body for creating a workflow; workspace_id comes from URL path only."""

    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    dag_definition: WorkflowDagDefinition
    publish: bool = False


@router.post(
    "/workspaces/{workspace_id}/workflows",
    response_model=WorkflowRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_workflow(
    workspace_id: uuid.UUID,
    payload: WorkspaceWorkflowCreateBody,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    _: Annotated[str, Depends(require_workspace_permission(Permission.WORKFLOWS_WRITE))],
) -> WorkflowRead:
    if payload.publish:
        await WorkspaceService.require_permission(
            session, workspace_id, current_user.id, Permission.WORKFLOWS_PUBLISH
        )
    wf = await WorkflowService.create_workflow(
        session,
        WorkflowCreate(
            workspace_id=workspace_id,
            name=payload.name,
            description=payload.description,
            dag_definition=payload.dag_definition,
            publish=payload.publish,
            created_by_user_id=current_user.id,
        ),
    )
    return WorkflowRead.model_validate(wf)


@router.get("/workspaces/{workspace_id}/workflows", response_model=list[WorkflowRead])
async def list_workflows(
    workspace_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    _: Annotated[str, Depends(require_workspace_permission(Permission.WORKFLOWS_READ))],
    is_active: bool | None = Query(default=True),
    search: str | None = Query(default=None, max_length=120),
    sort_by: Literal["created_at", "updated_at", "name"] = Query(default="created_at"),
    sort_order: Literal["asc", "desc"] = Query(default="desc"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[WorkflowRead]:
    items = await WorkflowService.list_workflows(
        session,
        workspace_id,
        is_active=is_active,
        search=search,
        sort_by=sort_by,
        sort_order=sort_order,
        limit=limit,
        offset=offset,
    )
    return [WorkflowRead.model_validate(w) for w in items]


@router.get("/workflows/{workflow_id}", response_model=WorkflowRead)
async def get_workflow(
    workflow_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> WorkflowRead:
    wf = await WorkflowService.get_workflow_by_id(session, workflow_id)
    await WorkspaceService.require_permission(
        session, wf.workspace_id, current_user.id, Permission.WORKFLOWS_READ
    )
    return WorkflowRead.model_validate(wf)


@router.patch("/workflows/{workflow_id}", response_model=WorkflowRead)
async def update_workflow(
    workflow_id: uuid.UUID,
    payload: WorkflowUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> WorkflowRead:
    wf = await WorkflowService.get_workflow_by_id(session, workflow_id)
    await WorkspaceService.require_permission(
        session, wf.workspace_id, current_user.id, Permission.WORKFLOWS_WRITE
    )
    updated = await WorkflowService.update_workflow(
        session, wf.workspace_id, wf.id, payload, actor_user_id=current_user.id
    )
    return WorkflowRead.model_validate(updated)


@router.delete("/workflows/{workflow_id}", status_code=status.HTTP_204_NO_CONTENT)
async def archive_workflow(
    workflow_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> None:
    wf = await WorkflowService.get_workflow_by_id(session, workflow_id)
    await WorkspaceService.require_permission(
        session, wf.workspace_id, current_user.id, Permission.WORKFLOWS_DELETE
    )
    await WorkflowService.archive_workflow(
        session, wf.workspace_id, wf.id, actor_user_id=current_user.id
    )


@router.post("/workflows/{workflow_id}/validate", response_model=WorkflowValidateResponse)
async def validate_workflow(
    workflow_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> WorkflowValidateResponse:
    wf = await WorkflowService.get_workflow_by_id(session, workflow_id)
    await WorkspaceService.require_permission(
        session, wf.workspace_id, current_user.id, Permission.WORKFLOWS_READ
    )
    return await WorkflowService.validate_workflow(session, wf.workspace_id, wf.id)


@router.post(
    "/workflows/{workflow_id}/publish",
    response_model=WorkflowVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def publish_workflow(
    workflow_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    payload: WorkflowPublishRequest | None = None,
) -> WorkflowVersionRead:
    wf = await WorkflowService.get_workflow_by_id(session, workflow_id)
    await WorkspaceService.require_permission(
        session, wf.workspace_id, current_user.id, Permission.WORKFLOWS_PUBLISH
    )
    version = await WorkflowService.publish_draft(
        session,
        wf.workspace_id,
        wf.id,
        expected_lock_version=payload.expected_lock_version if payload else None,
        actor_user_id=current_user.id,
    )
    return WorkflowVersionRead.model_validate(version)


@router.get("/workflows/{workflow_id}/versions", response_model=list[WorkflowVersionRead])
async def list_workflow_versions(
    workflow_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[WorkflowVersionRead]:
    wf = await WorkflowService.get_workflow_by_id(session, workflow_id)
    await WorkspaceService.require_permission(
        session, wf.workspace_id, current_user.id, Permission.WORKFLOWS_READ
    )
    versions = await WorkflowService.list_versions(
        session, wf.workspace_id, wf.id, limit=limit, offset=offset
    )
    return [WorkflowVersionRead.model_validate(v) for v in versions]


@router.get("/workflows/{workflow_id}/versions/{version_id}", response_model=WorkflowVersionRead)
async def get_workflow_version(
    workflow_id: uuid.UUID,
    version_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> WorkflowVersionRead:
    wf = await WorkflowService.get_workflow_by_id(session, workflow_id)
    await WorkspaceService.require_permission(
        session, wf.workspace_id, current_user.id, Permission.WORKFLOWS_READ
    )
    version = await WorkflowService.get_workflow_version(session, wf.workspace_id, version_id)
    return WorkflowVersionRead.model_validate(version)
