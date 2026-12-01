"""Validated environment settings. Connection strings are never included in repr."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, ValidationInfo, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_JWT_SECRET = "dev-only-insecure-jwt-secret-change-in-production-32bytes"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_prefix="TASKFLOWX_", extra="ignore", hide_input_in_errors=True
    )

    environment: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    database_url: SecretStr = SecretStr("postgresql+psycopg://localhost/taskflowx")
    rabbitmq_url: SecretStr = SecretStr("amqp://localhost/")
    redis_url: SecretStr = SecretStr("redis://localhost:6379/0")
    health_timeout_seconds: float = Field(default=2.0, ge=0.05, le=10)
    db_pool_size: int = Field(default=10, ge=1, le=100)
    db_max_overflow: int = Field(default=10, ge=0, le=100)
    db_pool_timeout_seconds: float = Field(default=10.0, ge=1.0, le=60.0)
    db_pool_recycle_seconds: int = Field(default=1800, ge=60, le=86400)
    jwt_secret_key: SecretStr = SecretStr(_DEV_JWT_SECRET)
    jwt_algorithm: Literal["HS256"] = "HS256"
    jwt_issuer: str = "taskflowx-api"
    jwt_audience: str = "taskflowx-clients"
    access_token_expire_minutes: int = Field(default=15, ge=1, le=120)
    refresh_token_expire_days: int = Field(default=7, ge=1, le=90)
    auth_rate_limit_attempts: int = Field(default=10, ge=1, le=1000)
    auth_rate_limit_window_seconds: int = Field(default=60, ge=1, le=3600)
    cookie_secure: bool = False
    scheduler_instance_id: str | None = None
    scheduler_poll_interval_seconds: float = Field(default=1.0, ge=0.1, le=60.0)
    scheduler_batch_size: int = Field(default=50, ge=1, le=500)
    scheduler_global_concurrency: int = Field(default=50, ge=1, le=5000)
    scheduler_workspace_concurrency: int = Field(default=20, ge=1, le=1000)
    scheduler_workflow_concurrency: int = Field(default=10, ge=1, le=500)
    scheduler_max_catch_up: int = Field(default=5, ge=1, le=50)
    scheduler_aging_seconds: int = Field(default=120, ge=1, le=86400)
    scheduler_health_port: int = Field(default=8001, ge=1024, le=65535)
    dispatcher_instance_id: str | None = None
    dispatcher_poll_interval_seconds: float = Field(default=0.5, ge=0.1, le=60.0)
    dispatcher_batch_size: int = Field(default=50, ge=1, le=500)
    dispatcher_claim_ttl_seconds: int = Field(default=30, ge=5, le=300)
    dispatcher_health_port: int = Field(default=8002, ge=1024, le=65535)
    worker_instance_id: str | None = None
    worker_concurrency: int = Field(default=4, ge=1, le=64)
    worker_prefetch_count: int = Field(default=8, ge=1, le=256)
    worker_heartbeat_interval_seconds: float = Field(default=5.0, ge=1.0, le=60.0)
    worker_heartbeat_timeout_seconds: int = Field(default=20, ge=5, le=300)
    worker_lease_duration_seconds: int = Field(default=30, ge=5, le=600)
    worker_lease_renew_interval_seconds: float = Field(default=10.0, ge=1.0, le=120.0)
    worker_process_pool_size: int = Field(default=2, ge=1, le=16)
    worker_health_port: int = Field(default=8003, ge=1024, le=65535)
    rabbitmq_connect_timeout_seconds: float = Field(default=5.0, ge=1.0, le=30.0)
    redis_channel_prefix: str = "taskflowx:events"
    event_relay_instance_id: str | None = None
    event_relay_poll_interval_seconds: float = Field(default=0.25, ge=0.05, le=30.0)
    event_relay_batch_size: int = Field(default=100, ge=1, le=500)
    event_relay_claim_ttl_seconds: int = Field(default=15, ge=5, le=300)
    event_relay_health_port: int = Field(default=8004, ge=1024, le=65535)
    event_retention_hours: int = Field(default=168, ge=1, le=8760)
    ws_max_connections: int = Field(default=500, ge=1, le=10000)
    ws_queue_maxsize: int = Field(default=100, ge=10, le=2000)
    ws_heartbeat_interval_seconds: float = Field(default=15.0, ge=2.0, le=120.0)
    ws_ticket_ttl_seconds: int = Field(default=30, ge=5, le=300)
    max_request_body_bytes: int = Field(default=1_048_576, ge=4096, le=10_485_760)
    max_task_config_bytes: int = Field(default=65_536, ge=1024, le=1_048_576)
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    @field_validator("database_url", "rabbitmq_url", "redis_url")
    @classmethod
    def validate_url(cls, value: SecretStr, info: ValidationInfo) -> SecretStr:
        from urllib.parse import urlsplit

        schemes = {
            "database_url": {"postgresql+psycopg"},
            "rabbitmq_url": {"amqp", "amqps"},
            "redis_url": {"redis", "rediss"},
        }
        parsed = urlsplit(value.get_secret_value())
        if parsed.scheme not in schemes[str(info.field_name)] or not parsed.hostname:
            raise ValueError("A valid connection URL with the supported driver is required")
        return value

    @field_validator("cors_origins")
    @classmethod
    def validate_origins(cls, values: list[str]) -> list[str]:
        from urllib.parse import urlsplit

        for value in values:
            parsed = urlsplit(value)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.path
                or parsed.query
                or parsed.fragment
                or parsed.username
                or "*" in value
            ):
                raise ValueError("CORS requires explicit HTTP(S) origins without paths")
        return values

    @model_validator(mode="after")
    def validate_production_security(self) -> "Settings":
        secret = self.jwt_secret_key.get_secret_value()
        if len(secret) < 32:
            raise ValueError("JWT secret key must be at least 32 characters")
        if self.environment == "production":
            if secret == _DEV_JWT_SECRET:
                raise ValueError("Production requires an explicit TASKFLOWX_JWT_SECRET_KEY")
            if not self.cookie_secure:
                raise ValueError("Production requires TASKFLOWX_COOKIE_SECURE=true")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
