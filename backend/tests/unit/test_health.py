import asyncio
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.health import readiness
from app.main import create_app


async def available() -> None:
    return None


async def unavailable() -> None:
    raise ConnectionError("amqp://private-user:private-password@internal-host/")


def probes():
    return {"postgresql": available, "rabbitmq": available, "redis": available}


def test_liveness_and_readiness_are_distinct():
    checks = {name: unavailable for name in probes()}
    with TestClient(create_app(Settings(_env_file=None), checks)) as client:
        live = client.get("/health/live")
        assert live.status_code == 200
        assert live.json() == {"status": "alive"}
        response = client.get("/health/ready")
        assert response.status_code == 503
        assert response.json()["status"] == "not_ready"
        assert "private-password" not in response.text
        assert "internal-host" not in response.text


@pytest.mark.parametrize("dependency", ["postgresql", "rabbitmq"])
def test_durable_dependency_failure_returns_503(dependency):
    checks = probes()
    checks[dependency] = unavailable
    with TestClient(create_app(Settings(_env_file=None), checks)) as client:
        assert client.get("/health/ready").status_code == 503


def test_redis_loss_degrades_without_blocking_readiness():
    checks = probes()
    checks["redis"] = unavailable
    with TestClient(create_app(Settings(_env_file=None), checks)) as client:
        response = client.get("/health/ready")
        assert response.status_code == 200
        assert response.json()["status"] == "degraded"
        assert response.json()["dependencies"]["redis"] == "down"


def test_healthy_response_headers_and_request_id():
    with TestClient(create_app(Settings(_env_file=None), probes())) as client:
        response = client.get("/health/ready", headers={"X-Request-ID": "untrusted"})
        assert response.status_code == 200
        assert response.json() == {"status": "ready", "dependencies": dict.fromkeys(probes(), "up")}
        UUID(response.headers["X-Request-ID"])
        assert response.headers["Cache-Control"] == "no-store"
        assert response.headers["X-Content-Type-Options"] == "nosniff"


async def test_slow_probes_run_concurrently_and_are_cancelled():
    started = set()
    cancelled = set()
    all_started = asyncio.Event()

    def make_probe(name):
        async def probe():
            started.add(name)
            if len(started) == 3:
                all_started.set()
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.add(name)

        return probe

    checks = {name: make_probe(name) for name in probes()}
    task = asyncio.create_task(readiness(checks, 0.2))
    await asyncio.wait_for(all_started.wait(), timeout=1)
    result = await asyncio.wait_for(task, timeout=1)
    assert cancelled == set(probes())
    assert result["status"] == "not_ready"


def test_cors_restricts_origins():
    with TestClient(create_app(Settings(_env_file=None), probes())) as client:
        for origin, expected in [("http://localhost:5173", True), ("https://evil.test", False)]:
            response = client.get("/health/live", headers={"Origin": origin})
            assert ("access-control-allow-origin" in response.headers) is expected


def test_production_hides_openapi():
    from pydantic import SecretStr

    with TestClient(
        create_app(
            Settings(
                environment="production",
                jwt_secret_key=SecretStr("prod-test-jwt-secret-key-32bytes-min"),
                cookie_secure=True,
                _env_file=None,
            ),
            probes(),
        )
    ) as client:
        assert client.get("/docs").status_code == 404
        assert client.get("/openapi.json").status_code == 404


def test_missing_probes_fail_early():
    with pytest.raises(ValueError, match="All three"):
        create_app(Settings(_env_file=None), {})
