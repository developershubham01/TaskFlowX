import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize(
    "module",
    ["app.scheduler.main", "app.messaging.dispatcher", "app.worker.main", "app.events.relay"],
)
def test_future_entrypoints_cannot_claim_success(module):
    result = subprocess.run(
        [sys.executable, "-m", module], capture_output=True, text=True, timeout=10
    )
    assert result.returncode == 2
    assert "not implemented in Phase 03" in result.stderr


def test_compose_structure_has_local_bindings_and_migration_gate():
    # Structural guard only; NOT a replacement for docker compose config/runtime validation.
    compose = yaml.safe_load((ROOT / "compose.yaml").read_text())
    services = compose["services"]
    assert set(services) == {"postgres", "rabbitmq", "redis", "api", "frontend", "migrate"}
    for service in services.values():
        assert "container_name" not in service
        for port in service.get("ports", []):
            assert port.startswith("127.0.0.1:")
    assert services["api"]["depends_on"]["migrate"]["condition"] == "service_completed_successfully"
    assert services["migrate"]["command"] == ["alembic", "upgrade", "head"]


def test_env_template_has_no_credentials():
    pairs = dict(
        line.split("=", 1)
        for line in (ROOT / ".env.example").read_text().splitlines()
        if line and not line.startswith("#")
    )
    assert pairs["POSTGRES_PASSWORD"] == ""
    assert pairs["RABBITMQ_DEFAULT_PASS"] == ""
    assert pairs["TASKFLOWX_DATABASE_URL"] == ""
