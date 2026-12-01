"""Pydantic schemas for workspace and membership management."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.rbac import CANONICAL_ROLES


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    slug: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    description: str | None = Field(default=None, max_length=500)


class WorkspaceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)


class WorkspaceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    description: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class MemberAddRequest(BaseModel):
    user_id: uuid.UUID | None = None
    email: str | None = Field(default=None, min_length=3, max_length=320)
    role_name: str = Field(min_length=2, max_length=32)

    @field_validator("role_name")
    @classmethod
    def validate_role(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in CANONICAL_ROLES:
            raise ValueError(f"Role must be one of: {', '.join(CANONICAL_ROLES)}")
        return normalized

    @model_validator(mode="after")
    def require_user_identifier(self) -> MemberAddRequest:
        if self.user_id is None and self.email is None:
            raise ValueError("Either user_id or email must be provided")
        return self


class MemberUpdateRequest(BaseModel):
    role_name: str = Field(min_length=2, max_length=32)

    @field_validator("role_name")
    @classmethod
    def validate_role(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in CANONICAL_ROLES:
            raise ValueError(f"Role must be one of: {', '.join(CANONICAL_ROLES)}")
        return normalized


class MemberRead(BaseModel):
    user_id: uuid.UUID
    email: str
    username: str
    full_name: str
    role_name: str
    created_at: datetime


class AuditLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID | None
    actor_user_id: uuid.UUID | None
    action: str
    resource_type: str
    resource_id: uuid.UUID | None
    details: dict[str, object]
    created_at: datetime
