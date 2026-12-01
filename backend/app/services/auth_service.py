"""Authentication, JWT issuance, refresh token rotation, and reuse detection."""

from __future__ import annotations

import logging
import uuid
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.db.base import utc_now
from app.db.models import AuditLog, RefreshSession, User
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserRead,
)
from app.services.exceptions import AuthenticationError, ConflictError, NotFoundError

logger = logging.getLogger("taskflowx.auth")


class AuthService:
    """Handles user registration, login, token rotation, and session revocation."""

    @staticmethod
    async def register(
        session: AsyncSession,
        payload: RegisterRequest,
        settings: Settings,
        *,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> tuple[TokenResponse, str]:
        user = User(
            email=payload.email,
            username=payload.username,
            full_name=payload.full_name,
            password_hash=hash_password(payload.password),
            is_active=True,
        )
        session.add(user)
        try:
            await session.flush()
        except IntegrityError as exc:
            raise ConflictError("An account with this email or username already exists") from exc

        session.add(
            AuditLog(
                actor_user_id=user.id,
                action="user_registered",
                resource_type="user",
                resource_id=user.id,
                details={},
            )
        )
        tokens, raw_refresh = await AuthService._issue_token_pair(
            session, user, settings, user_agent=user_agent, ip_address=ip_address
        )
        logger.info("auth_registered")
        return tokens, raw_refresh

    @staticmethod
    async def login(
        session: AsyncSession,
        payload: LoginRequest,
        settings: Settings,
        *,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> tuple[TokenResponse, str]:
        user = (
            await session.execute(select(User).where(User.email == payload.email))
        ).scalar_one_or_none()
        if (
            user is None
            or not user.is_active
            or not verify_password(payload.password, user.password_hash)
        ):
            logger.warning("auth_login_failed")
            raise AuthenticationError("Invalid email or password")

        session.add(
            AuditLog(
                actor_user_id=user.id,
                action="user_logged_in",
                resource_type="user",
                resource_id=user.id,
                details={},
            )
        )
        tokens, raw_refresh = await AuthService._issue_token_pair(
            session, user, settings, user_agent=user_agent, ip_address=ip_address
        )
        logger.info("auth_login_succeeded")
        return tokens, raw_refresh

    @staticmethod
    async def refresh(
        session: AsyncSession,
        raw_refresh_token: str,
        settings: Settings,
        *,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> tuple[TokenResponse, str]:
        token_digest = hash_token(raw_refresh_token)
        existing = (
            await session.execute(
                select(RefreshSession)
                .where(RefreshSession.token_hash == token_digest)
                .with_for_update()
            )
        ).scalar_one_or_none()

        if existing is None:
            raise AuthenticationError("Invalid refresh token")

        now = utc_now()
        if existing.revoked_at is not None:
            # Refresh token reuse detected: revoke the entire session family.
            await session.execute(
                update(RefreshSession)
                .where(
                    RefreshSession.family_id == existing.family_id,
                    RefreshSession.revoked_at.is_(None),
                )
                .values(revoked_at=now, revoke_reason="reuse_detected")
            )
            session.add(
                AuditLog(
                    actor_user_id=existing.user_id,
                    action="refresh_token_reuse_detected",
                    resource_type="refresh_session",
                    resource_id=existing.id,
                    details={"family_id": str(existing.family_id)},
                )
            )
            await session.commit()
            logger.warning("auth_token_reuse_detected")
            raise AuthenticationError("Refresh token has been revoked")

        if existing.expires_at <= now:
            existing.revoked_at = now
            existing.revoke_reason = "expired"
            await session.commit()
            raise AuthenticationError("Refresh token has expired")

        user = (
            await session.execute(select(User).where(User.id == existing.user_id))
        ).scalar_one_or_none()
        if user is None or not user.is_active:
            existing.revoked_at = now
            existing.revoke_reason = "user_inactive"
            await session.commit()
            raise AuthenticationError("User account is inactive")

        new_raw = generate_refresh_token()
        new_session = RefreshSession(
            user_id=user.id,
            family_id=existing.family_id,
            token_hash=hash_token(new_raw),
            expires_at=now + timedelta(days=settings.refresh_token_expire_days),
            user_agent=user_agent[:255] if user_agent else None,
            ip_address=ip_address[:64] if ip_address else None,
        )
        session.add(new_session)
        await session.flush()

        existing.revoked_at = now
        existing.revoke_reason = "rotated"
        existing.replaced_by_session_id = new_session.id

        access_token, expires_in = create_access_token(user.id, settings)
        logger.info("auth_token_refreshed")
        return (
            TokenResponse(
                access_token=access_token,
                expires_in=expires_in,
                refresh_token=new_raw,
                user=UserRead.model_validate(user),
            ),
            new_raw,
        )

    @staticmethod
    async def logout(
        session: AsyncSession, raw_refresh_token: str | None, user_id: uuid.UUID | None
    ) -> None:
        now = utc_now()
        if raw_refresh_token:
            token_digest = hash_token(raw_refresh_token)
            existing = (
                await session.execute(
                    select(RefreshSession).where(RefreshSession.token_hash == token_digest)
                )
            ).scalar_one_or_none()
            if existing is not None and existing.revoked_at is None:
                await session.execute(
                    update(RefreshSession)
                    .where(
                        RefreshSession.family_id == existing.family_id,
                        RefreshSession.revoked_at.is_(None),
                    )
                    .values(revoked_at=now, revoke_reason="logout")
                )
        elif user_id is not None:
            await session.execute(
                update(RefreshSession)
                .where(RefreshSession.user_id == user_id, RefreshSession.revoked_at.is_(None))
                .values(revoked_at=now, revoke_reason="logout")
            )
        logger.info("auth_logged_out")

    @staticmethod
    async def change_password(
        session: AsyncSession, user: User, payload: ChangePasswordRequest
    ) -> None:
        if not verify_password(payload.current_password, user.password_hash):
            raise AuthenticationError("Current password is incorrect")
        user.password_hash = hash_password(payload.new_password)
        now = utc_now()
        await session.execute(
            update(RefreshSession)
            .where(RefreshSession.user_id == user.id, RefreshSession.revoked_at.is_(None))
            .values(revoked_at=now, revoke_reason="password_changed")
        )
        session.add(
            AuditLog(
                actor_user_id=user.id,
                action="password_changed",
                resource_type="user",
                resource_id=user.id,
                details={},
            )
        )
        await session.flush()
        logger.info("auth_password_changed")

    @staticmethod
    async def set_account_active(
        session: AsyncSession, target_user_id: uuid.UUID, is_active: bool
    ) -> User:
        user = (
            await session.execute(select(User).where(User.id == target_user_id))
        ).scalar_one_or_none()
        if user is None:
            raise NotFoundError("User not found")
        user.is_active = is_active
        if not is_active:
            await session.execute(
                update(RefreshSession)
                .where(RefreshSession.user_id == user.id, RefreshSession.revoked_at.is_(None))
                .values(revoked_at=utc_now(), revoke_reason="account_deactivated")
            )
        await session.flush()
        return user

    @staticmethod
    async def _issue_token_pair(
        session: AsyncSession,
        user: User,
        settings: Settings,
        *,
        user_agent: str | None,
        ip_address: str | None,
    ) -> tuple[TokenResponse, str]:
        raw_refresh = generate_refresh_token()
        refresh_session = RefreshSession(
            user_id=user.id,
            family_id=uuid.uuid4(),
            token_hash=hash_token(raw_refresh),
            expires_at=utc_now() + timedelta(days=settings.refresh_token_expire_days),
            user_agent=user_agent[:255] if user_agent else None,
            ip_address=ip_address[:64] if ip_address else None,
        )
        session.add(refresh_session)
        await session.flush()

        access_token, expires_in = create_access_token(user.id, settings)
        return (
            TokenResponse(
                access_token=access_token,
                expires_in=expires_in,
                refresh_token=raw_refresh,
                user=UserRead.model_validate(user),
            ),
            raw_refresh,
        )
