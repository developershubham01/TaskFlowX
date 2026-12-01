"""FastAPI dependency injection helpers for DB sessions, auth, RBAC, and rate limiting."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Callable, Coroutine
from typing import Annotated, Any

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.rate_limit import RateLimiter
from app.core.rbac import Permission
from app.core.security import TokenValidationError, decode_access_token
from app.db.models import User
from app.db.session import DatabaseManager
from app.services.exceptions import AuthenticationError
from app.services.workspace_service import WorkspaceService

_bearer_scheme = HTTPBearer(auto_error=False)


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings  # type: ignore[no-any-return]


def get_db_manager(request: Request) -> DatabaseManager:
    return request.app.state.db_manager  # type: ignore[no-any-return]


def get_rate_limiter(request: Request) -> RateLimiter:
    return request.app.state.rate_limiter  # type: ignore[no-any-return]


async def get_db_session(
    db: Annotated[DatabaseManager, Depends(get_db_manager)],
) -> AsyncIterator[AsyncSession]:
    """Provide a transactional async session per request."""
    async with db.transaction() as session:
        yield session


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> User:
    """Validate Bearer JWT and return the active User."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Authentication required")
    try:
        user_id = decode_access_token(credentials.credentials, settings)
    except TokenValidationError as exc:
        raise AuthenticationError(str(exc)) from exc

    user = (await session.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None or not user.is_active:
        raise AuthenticationError("User account is inactive or does not exist")
    return user


def require_workspace_permission(
    permission: Permission,
) -> Callable[..., Coroutine[Any, Any, str]]:
    """Dependency factory enforcing workspace membership and RBAC permission."""

    async def _check(
        workspace_id: uuid.UUID,
        current_user: Annotated[User, Depends(get_current_user)],
        session: Annotated[AsyncSession, Depends(get_db_session)],
    ) -> str:
        return await WorkspaceService.require_permission(
            session, workspace_id, current_user.id, permission
        )

    return _check
