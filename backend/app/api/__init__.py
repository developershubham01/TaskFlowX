"""API routers package."""

from app.api.auth import router as auth_router
from app.api.monitoring import router as monitoring_router
from app.api.runs import router as runs_router
from app.api.schedules import router as schedules_router
from app.api.workflows import router as workflows_router
from app.api.workspaces import router as workspaces_router
from app.api.ws import router as ws_router

__all__ = [
    "auth_router",
    "monitoring_router",
    "runs_router",
    "schedules_router",
    "workflows_router",
    "workspaces_router",
    "ws_router",
]
