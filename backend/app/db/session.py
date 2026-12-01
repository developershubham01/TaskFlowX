"""Async SQLAlchemy engine, connection pooling, and transaction management."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings


def create_engine_from_settings(settings: Settings) -> AsyncEngine:
    """Create a pooled async PostgreSQL engine from validated settings."""
    return create_async_engine(
        settings.database_url.get_secret_value(),
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout_seconds,
        pool_recycle=settings.db_pool_recycle_seconds,
        pool_pre_ping=True,
    )


@asynccontextmanager
async def transaction_scope(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """Provide an async session wrapped in an explicit transaction with rollback on error."""
    async with session_factory() as session:
        async with session.begin():
            yield session


class DatabaseManager:
    """Owns the async engine and session factory for an application or worker process."""

    def __init__(self, settings: Settings) -> None:
        self.engine: AsyncEngine = create_engine_from_settings(settings)
        self.session_factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
            bind=self.engine,
            expire_on_commit=False,
            autoflush=False,
        )

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        """Yield an unmanaged session; caller controls commit/rollback."""
        async with self.session_factory() as session:
            yield session

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[AsyncSession]:
        """Yield a session inside a transaction that commits on exit or rolls back on error."""
        async with transaction_scope(self.session_factory) as session:
            yield session

    async def dispose(self) -> None:
        """Close all pooled connections."""
        await self.engine.dispose()
