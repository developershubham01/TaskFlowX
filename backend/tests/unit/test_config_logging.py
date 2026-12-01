import json
import logging

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.logging import JsonFormatter


@pytest.mark.parametrize(
    "origin", ["*", "https://example.test/path", "https://user:pass@example.test", "file:///tmp"]
)
def test_cors_configuration_rejects_unsafe_origins(origin):
    with pytest.raises(ValidationError):
        Settings(cors_origins=[origin], _env_file=None)


@pytest.mark.parametrize("timeout", [0, -1, 11])
def test_dependency_timeouts_are_bounded(timeout):
    with pytest.raises(ValidationError):
        Settings(health_timeout_seconds=timeout, _env_file=None)


def test_configuration_reads_environment_and_hides_secrets(monkeypatch):
    secret_url = "postgresql+psycopg://user:super-secret@localhost/taskflowx"
    monkeypatch.setenv("TASKFLOWX_DATABASE_URL", secret_url)
    monkeypatch.setenv("TASKFLOWX_HEALTH_TIMEOUT_SECONDS", "0.5")
    settings = Settings(_env_file=None)
    assert settings.database_url.get_secret_value() == secret_url
    assert settings.health_timeout_seconds == 0.5
    assert "super-secret" not in repr(settings)


def test_bad_connection_url_does_not_leak_input():
    with pytest.raises(ValidationError) as error:
        Settings(database_url="mysql://user:private-password@host/db", _env_file=None)
    assert "private-password" not in str(error.value)


def test_json_logging_omits_untrusted_messages_and_exception_details():
    record = logging.LogRecord("library", logging.ERROR, "", 0, "amqp://user:secret@host", (), None)
    record.password = "private-password"
    record.exc_info = (ValueError, ValueError("secret payload"), None)
    rendered = JsonFormatter().format(record)
    assert json.loads(rendered)["event"] == "library_log"
    assert "secret" not in rendered
    assert "password" not in rendered


def test_json_logging_preserves_safe_correlation_fields():
    record = logging.LogRecord("taskflowx.api", logging.INFO, "", 0, "request_completed", (), None)
    record.request_id = "generated-id"
    record.status_code = 200
    record.duration_ms = 1.25
    payload = json.loads(JsonFormatter().format(record))
    assert payload["request_id"] == "generated-id"
    assert payload["status_code"] == 200
    assert payload["event"] == "request_completed"
