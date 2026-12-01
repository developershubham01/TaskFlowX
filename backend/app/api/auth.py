"""Authentication REST endpoints (/api/v1/auth/*)."""

from __future__ import annotations

import secrets
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Header, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import (
    get_app_settings,
    get_current_user,
    get_db_session,
    get_rate_limiter,
)
from app.core.config import Settings
from app.core.rate_limit import RateLimiter
from app.db.models import User
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserRead,
)
from app.services.auth_service import AuthService
from app.services.exceptions import AuthenticationError

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

REFRESH_COOKIE_NAME = "taskflowx_refresh"
CSRF_COOKIE_NAME = "taskflowx_csrf"


def _set_auth_cookies(response: Response, refresh_token: str, settings: Settings) -> None:
    max_age = settings.refresh_token_expire_days * 86400
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/api/v1/auth",
        max_age=max_age,
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=secrets.token_urlsafe(24),
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/api/v1/auth",
        max_age=max_age,
    )


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(key=REFRESH_COOKIE_NAME, path="/api/v1/auth")
    response.delete_cookie(key=CSRF_COOKIE_NAME, path="/api/v1/auth")


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
) -> TokenResponse:
    await rate_limiter.check("auth_register", _client_ip(request))
    tokens, raw_refresh = await AuthService.register(
        session,
        payload,
        settings,
        user_agent=request.headers.get("User-Agent"),
        ip_address=_client_ip(request),
    )
    _set_auth_cookies(response, raw_refresh, settings)
    return tokens


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
) -> TokenResponse:
    await rate_limiter.check("auth_login", f"{_client_ip(request)}:{payload.email}")
    tokens, raw_refresh = await AuthService.login(
        session,
        payload,
        settings,
        user_agent=request.headers.get("User-Agent"),
        ip_address=_client_ip(request),
    )
    _set_auth_cookies(response, raw_refresh, settings)
    return tokens


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    payload: RefreshRequest | None = None,
    refresh_cookie: Annotated[str | None, Cookie(alias=REFRESH_COOKIE_NAME)] = None,
    csrf_cookie: Annotated[str | None, Cookie(alias=CSRF_COOKIE_NAME)] = None,
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> TokenResponse:
    raw_token = payload.refresh_token if payload and payload.refresh_token else None
    if raw_token is None:
        if refresh_cookie is None:
            raise AuthenticationError("Refresh token is required")
        if (
            not csrf_cookie
            or not x_csrf_token
            or not secrets.compare_digest(csrf_cookie, x_csrf_token)
        ):
            raise AuthenticationError("CSRF validation failed for cookie refresh")
        raw_token = refresh_cookie

    tokens, new_raw = await AuthService.refresh(
        session,
        raw_token,
        settings,
        user_agent=request.headers.get("User-Agent"),
        ip_address=_client_ip(request),
    )
    _set_auth_cookies(response, new_raw, settings)
    return tokens


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    payload: LogoutRequest | None = None,
    refresh_cookie: Annotated[str | None, Cookie(alias=REFRESH_COOKIE_NAME)] = None,
    csrf_cookie: Annotated[str | None, Cookie(alias=CSRF_COOKIE_NAME)] = None,
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> None:
    raw_token = payload.refresh_token if payload and payload.refresh_token else None
    if raw_token is None and refresh_cookie is not None:
        if (
            not csrf_cookie
            or not x_csrf_token
            or not secrets.compare_digest(csrf_cookie, x_csrf_token)
        ):
            raise AuthenticationError("CSRF validation failed for cookie logout")
        raw_token = refresh_cookie

    await AuthService.logout(session, raw_token, None)
    _clear_auth_cookies(response)


@router.get("/me", response_model=UserRead)
async def me(current_user: Annotated[User, Depends(get_current_user)]) -> UserRead:
    return UserRead.model_validate(current_user)


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    payload: ChangePasswordRequest,
    response: Response,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> None:
    await AuthService.change_password(session, current_user, payload)
    _clear_auth_cookies(response)
