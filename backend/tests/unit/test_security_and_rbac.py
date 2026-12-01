"""Unit tests for Phase 05 JWT validation, RBAC matrix, rate limiting, and cron validation."""

import uuid
from datetime import timedelta

import jwt
import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import Settings
from app.core.rate_limit import InMemoryRateLimiterBackend, RateLimiter, RateLimitExceededError
from app.core.rbac import Permission, has_permission
from app.core.security import (
    TokenValidationError,
    create_access_token,
    decode_access_token,
    validate_password_strength,
)
from app.schemas.run import ScheduleCreateRequest


def test_jwt_create_and_validate_rejects_tampered_and_expired() -> None:
    settings = Settings()
    uid = uuid.uuid4()
    token, expires_in = create_access_token(uid, settings)
    assert expires_in == settings.access_token_expire_minutes * 60
    assert decode_access_token(token, settings) == uid

    # Tampered signature
    tampered = token[:-2] + ("aa" if not token.endswith("aa") else "bb")
    with pytest.raises(TokenValidationError):
        decode_access_token(tampered, settings)

    # Expired token
    expired_token, _ = create_access_token(uid, settings, expires_delta=timedelta(seconds=-5))
    with pytest.raises(TokenValidationError):
        decode_access_token(expired_token, settings)

    # Wrong issuer/audience
    wrong_iss = jwt.encode(
        {
            "sub": str(uid),
            "iss": "evil-issuer",
            "aud": settings.jwt_audience,
            "iat": 1_700_000_000,
            "exp": 9_999_999_999,
            "typ": "access",
        },
        settings.jwt_secret_key.get_secret_value(),
        algorithm="HS256",
    )
    with pytest.raises(TokenValidationError):
        decode_access_token(wrong_iss, settings)


def test_production_settings_reject_dev_jwt_secret_and_insecure_cookie() -> None:
    with pytest.raises(ValidationError):
        Settings(environment="production")
    with pytest.raises(ValidationError):
        Settings(
            environment="production",
            jwt_secret_key=SecretStr("a" * 32),
            cookie_secure=False,
        )
    prod = Settings(
        environment="production",
        jwt_secret_key=SecretStr("a" * 32),
        cookie_secure=True,
    )
    assert prod.cookie_secure is True


def test_rbac_permission_matrix() -> None:
    assert has_permission("owner", Permission.WORKSPACE_DELETE) is True
    assert has_permission("admin", Permission.WORKSPACE_DELETE) is False
    assert has_permission("admin", Permission.MEMBERS_MANAGE) is True
    assert has_permission("developer", Permission.WORKFLOWS_PUBLISH) is True
    assert has_permission("developer", Permission.MEMBERS_MANAGE) is False
    assert has_permission("viewer", Permission.WORKFLOWS_READ) is True
    assert has_permission("viewer", Permission.RUNS_CREATE) is False
    assert has_permission("viewer", Permission.RUNS_CANCEL) is False


async def test_in_memory_rate_limiter_blocks_after_threshold() -> None:
    limiter = RateLimiter(InMemoryRateLimiterBackend(), max_attempts=3, window_seconds=60)
    await limiter.check("login", "user@test.local")
    await limiter.check("login", "user@test.local")
    await limiter.check("login", "user@test.local")
    with pytest.raises(RateLimitExceededError):
        await limiter.check("login", "user@test.local")


def test_schedule_schema_validates_cron_and_timezone() -> None:
    valid = ScheduleCreateRequest(
        name="nightly", cron_expression="0 2 * * *", timezone="Asia/Kolkata"
    )
    assert valid.timezone == "Asia/Kolkata"

    with pytest.raises(ValidationError):
        ScheduleCreateRequest(name="bad-cron", cron_expression="not a cron", timezone="UTC")

    with pytest.raises(ValidationError):
        ScheduleCreateRequest(
            name="bad-tz", cron_expression="0 * * * *", timezone="Mars/Olympus_Mons"
        )


def test_password_strength_validation() -> None:
    validate_password_strength("StrongPass123!")
    with pytest.raises(ValueError):
        validate_password_strength("short1")
    with pytest.raises(ValueError):
        validate_password_strength("onlyletters")
    with pytest.raises(ValueError):
        validate_password_strength("123456789")
