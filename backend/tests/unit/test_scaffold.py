from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]


def test_compose_structure_has_local_bindings_and_migration_gate():
    # Structural guard only; NOT a replacement for docker compose config/runtime validation.
    compose = yaml.safe_load((ROOT / "compose.yaml").read_text())
    services = compose["services"]
    expected = {
        "postgres",
        "rabbitmq",
        "redis",
        "api",
        "scheduler",
        "dispatcher",
        "worker",
        "event-relay",
        "frontend",
        "migrate",
        "prometheus",
        "grafana",
        "alertmanager",
        "postgres-exporter",
        "redis-exporter",
        "loki",
        "alloy",
    }
    assert expected.issubset(set(services))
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
