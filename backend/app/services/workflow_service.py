"""Workspace-isolated workflow creation, versioning, and DAG persistence service."""

from __future__ import annotations

import hashlib
import json
import uuid
from collections import deque
from typing import Any, Literal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import (
    AuditLog,
    TaskDefinition,
    TaskDependency,
    Workflow,
    WorkflowVersion,
)
from app.events.publisher import emit_lifecycle_event
from app.schemas.workflow import (
    WorkflowCreate,
    WorkflowDagDefinition,
    WorkflowUpdate,
    WorkflowValidateResponse,
)
from app.services.exceptions import ConflictError, NotFoundError


class WorkflowNotFoundError(NotFoundError):
    """Raised when a workflow or version does not exist in the target workspace."""


class WorkflowConflictError(ConflictError):
    """Raised on duplicate names or optimistic lock version mismatches."""


def compute_dag_checksum(dag_dict: dict[str, Any]) -> str:
    """Compute a deterministic SHA-256 checksum for an immutable DAG snapshot."""
    canonical = json.dumps(dag_dict, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class WorkflowService:
    """Async repository/service for workflows and immutable workflow versions."""

    @staticmethod
    async def create_workflow(session: AsyncSession, payload: WorkflowCreate) -> Workflow:
        """Create a workflow draft and optionally publish version 1 in the same transaction."""
        dag_dict = payload.dag_definition.model_dump(mode="json")
        workflow = Workflow(
            workspace_id=payload.workspace_id,
            name=payload.name,
            description=payload.description,
            draft_definition=dag_dict,
            created_by_user_id=payload.created_by_user_id,
        )
        session.add(workflow)
        try:
            await session.flush()
        except IntegrityError as exc:
            raise WorkflowConflictError(
                f"Workflow '{payload.name}' already exists in workspace"
            ) from exc

        await emit_lifecycle_event(
            session,
            event_type="workflow.created",
            stream_key=f"workspace:{workflow.workspace_id}",
            workspace_id=workflow.workspace_id,
            workflow_id=workflow.id,
            payload={"name": workflow.name},
        )

        if payload.publish:
            await WorkflowService._create_version_records(
                session=session,
                workflow=workflow,
                dag=payload.dag_definition,
                dag_dict=dag_dict,
                version_number=1,
                actor_user_id=payload.created_by_user_id,
            )

        return workflow

    @staticmethod
    async def publish_draft(
        session: AsyncSession,
        workspace_id: uuid.UUID,
        workflow_id: uuid.UUID,
        expected_lock_version: int | None = None,
        actor_user_id: uuid.UUID | None = None,
    ) -> WorkflowVersion:
        """Validate the current draft and publish a new immutable WorkflowVersion."""
        workflow = await WorkflowService.get_workflow(session, workspace_id, workflow_id)
        if expected_lock_version is not None and workflow.lock_version != expected_lock_version:
            raise WorkflowConflictError("Workflow was modified concurrently")

        dag = WorkflowDagDefinition.model_validate(workflow.draft_definition)
        dag_dict = dag.model_dump(mode="json")

        max_ver_stmt = select(func.coalesce(func.max(WorkflowVersion.version_number), 0)).where(
            WorkflowVersion.workflow_id == workflow.id
        )
        current_max = (await session.execute(max_ver_stmt)).scalar_one()
        next_version_number = int(current_max) + 1

        version = await WorkflowService._create_version_records(
            session=session,
            workflow=workflow,
            dag=dag,
            dag_dict=dag_dict,
            version_number=next_version_number,
            actor_user_id=actor_user_id,
        )
        return await WorkflowService.get_workflow_version(session, workspace_id, version.id)

    @staticmethod
    async def _create_version_records(
        session: AsyncSession,
        workflow: Workflow,
        dag: WorkflowDagDefinition,
        dag_dict: dict[str, Any],
        version_number: int,
        actor_user_id: uuid.UUID | None,
    ) -> WorkflowVersion:
        version = WorkflowVersion(
            workspace_id=workflow.workspace_id,
            workflow_id=workflow.id,
            version_number=version_number,
            dag_definition=dag_dict,
            checksum=compute_dag_checksum(dag_dict),
            is_published=True,
            created_by_user_id=actor_user_id,
        )
        session.add(version)
        await session.flush()

        task_by_key: dict[str, TaskDefinition] = {}
        for node in dag.nodes:
            task_def = TaskDefinition(
                workspace_id=workflow.workspace_id,
                workflow_version_id=version.id,
                node_key=node.node_key,
                display_name=node.display_name,
                task_type=node.task_type,
                priority=node.priority,
                max_attempts=node.max_attempts,
                timeout_seconds=node.timeout_seconds,
                retry_backoff_seconds=node.retry_backoff_seconds,
                config=node.config,
            )
            session.add(task_def)
            task_by_key[node.node_key] = task_def

        await session.flush()

        for edge in dag.edges:
            dep = TaskDependency(
                workflow_version_id=version.id,
                upstream_task_id=task_by_key[edge.upstream_node_key].id,
                downstream_task_id=task_by_key[edge.downstream_node_key].id,
            )
            session.add(dep)

        workflow.published_version_id = version.id
        await emit_lifecycle_event(
            session,
            event_type="workflow.published",
            stream_key=f"workspace:{workflow.workspace_id}",
            workspace_id=workflow.workspace_id,
            workflow_id=workflow.id,
            payload={"version_number": version.version_number, "checksum": version.checksum},
        )
        await session.flush()
        return version

    @staticmethod
    async def get_workflow(
        session: AsyncSession, workspace_id: uuid.UUID, workflow_id: uuid.UUID
    ) -> Workflow:
        """Retrieve a workflow scoped strictly to its workspace."""
        stmt = select(Workflow).where(
            Workflow.id == workflow_id, Workflow.workspace_id == workspace_id
        )
        workflow = (await session.execute(stmt)).scalar_one_or_none()
        if workflow is None:
            raise WorkflowNotFoundError(f"Workflow {workflow_id} not found in workspace")
        return workflow

    @staticmethod
    async def get_workflow_by_id(session: AsyncSession, workflow_id: uuid.UUID) -> Workflow:
        """Retrieve a workflow by ID prior to workspace RBAC check."""
        workflow = (
            await session.execute(select(Workflow).where(Workflow.id == workflow_id))
        ).scalar_one_or_none()
        if workflow is None:
            raise WorkflowNotFoundError(f"Workflow {workflow_id} not found")
        return workflow

    @staticmethod
    async def update_workflow(
        session: AsyncSession,
        workspace_id: uuid.UUID,
        workflow_id: uuid.UUID,
        payload: WorkflowUpdate,
        actor_user_id: uuid.UUID | None = None,
    ) -> Workflow:
        """Update a workflow draft with optimistic concurrency control."""
        workflow = await WorkflowService.get_workflow(session, workspace_id, workflow_id)
        if workflow.lock_version != payload.expected_lock_version:
            raise WorkflowConflictError("Workflow was modified concurrently")

        if payload.name is not None:
            workflow.name = payload.name
        if payload.description is not None:
            workflow.description = payload.description
        if payload.dag_definition is not None:
            workflow.draft_definition = payload.dag_definition.model_dump(mode="json")

        try:
            await session.flush()
        except IntegrityError as exc:
            raise WorkflowConflictError("Workflow name already exists in workspace") from exc

        session.add(
            AuditLog(
                workspace_id=workspace_id,
                actor_user_id=actor_user_id,
                action="workflow_updated",
                resource_type="workflow",
                resource_id=workflow.id,
                details={"lock_version": workflow.lock_version},
            )
        )
        await session.flush()
        return workflow

    @staticmethod
    async def archive_workflow(
        session: AsyncSession,
        workspace_id: uuid.UUID,
        workflow_id: uuid.UUID,
        actor_user_id: uuid.UUID | None = None,
    ) -> None:
        """Soft-archive a workflow without deleting immutable version history."""
        workflow = await WorkflowService.get_workflow(session, workspace_id, workflow_id)
        workflow.is_active = False
        session.add(
            AuditLog(
                workspace_id=workspace_id,
                actor_user_id=actor_user_id,
                action="workflow_archived",
                resource_type="workflow",
                resource_id=workflow.id,
                details={},
            )
        )
        await session.flush()

    @staticmethod
    async def validate_workflow(
        session: AsyncSession, workspace_id: uuid.UUID, workflow_id: uuid.UUID
    ) -> WorkflowValidateResponse:
        """Validate the current workflow draft DAG and return Kahn topological order."""
        workflow = await WorkflowService.get_workflow(session, workspace_id, workflow_id)
        dag = WorkflowDagDefinition.model_validate(workflow.draft_definition)
        in_degree: dict[str, int] = {n.node_key: 0 for n in dag.nodes}
        adjacency: dict[str, list[str]] = {n.node_key: [] for n in dag.nodes}
        for edge in dag.edges:
            adjacency[edge.upstream_node_key].append(edge.downstream_node_key)
            in_degree[edge.downstream_node_key] += 1

        queue = deque(key for key, deg in in_degree.items() if deg == 0)
        order: list[str] = []
        while queue:
            current = queue.popleft()
            order.append(current)
            for nxt in adjacency[current]:
                in_degree[nxt] -= 1
                if in_degree[nxt] == 0:
                    queue.append(nxt)

        return WorkflowValidateResponse(
            valid=True,
            topological_order=order,
            node_count=len(dag.nodes),
            edge_count=len(dag.edges),
        )

    @staticmethod
    async def list_workflows(
        session: AsyncSession,
        workspace_id: uuid.UUID,
        *,
        is_active: bool | None = True,
        search: str | None = None,
        sort_by: Literal["created_at", "updated_at", "name"] = "created_at",
        sort_order: Literal["asc", "desc"] = "desc",
        limit: int = 50,
        offset: int = 0,
    ) -> list[Workflow]:
        """List workflows in a workspace with filtering, sorting, and pagination."""
        stmt = select(Workflow).where(Workflow.workspace_id == workspace_id)
        if is_active is not None:
            stmt = stmt.where(Workflow.is_active.is_(is_active))
        if search:
            stmt = stmt.where(Workflow.name.ilike(f"%{search.strip()}%"))

        sort_col = {
            "created_at": Workflow.created_at,
            "updated_at": Workflow.updated_at,
            "name": Workflow.name,
        }[sort_by]
        stmt = stmt.order_by(sort_col.asc() if sort_order == "asc" else sort_col.desc())
        stmt = stmt.limit(limit).offset(offset)
        return list((await session.execute(stmt)).scalars().all())

    @staticmethod
    async def list_versions(
        session: AsyncSession,
        workspace_id: uuid.UUID,
        workflow_id: uuid.UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[WorkflowVersion]:
        """List immutable versions of a workflow."""
        await WorkflowService.get_workflow(session, workspace_id, workflow_id)
        stmt = (
            select(WorkflowVersion)
            .where(
                WorkflowVersion.workspace_id == workspace_id,
                WorkflowVersion.workflow_id == workflow_id,
            )
            .order_by(WorkflowVersion.version_number.desc())
            .limit(limit)
            .offset(offset)
        )
        return list((await session.execute(stmt)).scalars().all())

    @staticmethod
    async def get_workflow_version(
        session: AsyncSession, workspace_id: uuid.UUID, version_id: uuid.UUID
    ) -> WorkflowVersion:
        """Retrieve an immutable workflow version with its task definitions and dependencies."""
        stmt = (
            select(WorkflowVersion)
            .options(
                selectinload(WorkflowVersion.task_definitions),
                selectinload(WorkflowVersion.task_dependencies),
            )
            .where(
                WorkflowVersion.id == version_id,
                WorkflowVersion.workspace_id == workspace_id,
            )
        )
        version = (await session.execute(stmt)).scalar_one_or_none()
        if version is None:
            raise WorkflowNotFoundError(f"WorkflowVersion {version_id} not found in workspace")
        return version
