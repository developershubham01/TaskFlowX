"""Controlled Locust load test targeting TaskFlowX API with isolated user registration."""

from __future__ import annotations

import os

import httpx
from locust import HttpUser, between, events, task

_SHARED_TOKEN: str | None = None
_SHARED_WORKSPACE_ID: str | None = None


@events.test_start.add_listener
def _setup_shared_session(environment, **kwargs) -> None:  # type: ignore[no-untyped-def]
    global _SHARED_TOKEN, _SHARED_WORKSPACE_ID
    base_url = (environment.host or "http://127.0.0.1:8001").rstrip("/")
    email = os.getenv("TASKFLOWX_LOAD_EMAIL", "admin@taskflowx.local")
    password = os.getenv("TASKFLOWX_LOAD_PASSWORD", "TaskFlowX-Dev-Only-ChangeMe!")
    with httpx.Client(base_url=base_url, timeout=10.0) as client:
        res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        res.raise_for_status()
        _SHARED_TOKEN = res.json()["access_token"]
        ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {_SHARED_TOKEN}"})
        ws.raise_for_status()
        _SHARED_WORKSPACE_ID = ws.json()[0]["id"]


class TaskFlowXApiUser(HttpUser):
    wait_time = between(0.2, 0.8)

    @property
    def token(self) -> str | None:
        return _SHARED_TOKEN

    @property
    def workspace_id(self) -> str | None:
        return _SHARED_WORKSPACE_ID

    @task(3)
    def health_live(self) -> None:
        self.client.get("/health/live", name="/health/live")

    @task(2)
    def list_workflows(self) -> None:
        if not self.token or not self.workspace_id:
            return
        self.client.get(
            f"/api/v1/workspaces/{self.workspace_id}/workflows",
            headers={"Authorization": f"Bearer {self.token}"},
            name="/api/v1/workspaces/{id}/workflows",
        )

    @task(2)
    def workspace_analytics(self) -> None:
        if not self.token or not self.workspace_id:
            return
        self.client.get(
            f"/api/v1/workspaces/{self.workspace_id}/analytics?range=7d&granularity=day",
            headers={"Authorization": f"Bearer {self.token}"},
            name="/api/v1/workspaces/{id}/analytics",
        )

    @task(1)
    def list_notifications(self) -> None:
        if not self.token:
            return
        self.client.get(
            "/api/v1/notifications",
            headers={"Authorization": f"Bearer {self.token}"},
            name="/api/v1/notifications",
        )
