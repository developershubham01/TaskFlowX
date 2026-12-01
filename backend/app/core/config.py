"""Validated environment settings. Connection strings are never included in repr."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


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


@lru_cache
def get_settings() -> Settings:
    return Settings()
