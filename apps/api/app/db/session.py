"""Conexión a PostgreSQL mediante SQLAlchemy asíncrono (driver asyncpg).

Todas las consultas usan SQLAlchemy con parámetros enlazados: nunca se
construye SQL concatenando cadenas, lo que previene la inyección SQL.
"""

import asyncio
from collections.abc import AsyncIterator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings


class Database:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._engine: AsyncEngine | None = None
        self._sessionmaker: async_sessionmaker[AsyncSession] | None = None

    @property
    def configured(self) -> bool:
        return self._settings.async_database_url is not None

    def connect(self) -> None:
        url = self._settings.async_database_url
        if url is None or self._engine is not None:
            return
        self._engine = create_async_engine(
            url,
            pool_size=self._settings.database_pool_size,
            pool_pre_ping=True,
            connect_args={"timeout": self._settings.database_timeout_seconds},
        )
        self._sessionmaker = async_sessionmaker(self._engine, expire_on_commit=False)

    async def disconnect(self) -> None:
        if self._engine is not None:
            await self._engine.dispose()
            self._engine = None
            self._sessionmaker = None

    async def ping(self) -> None:
        """Lanza una excepción si la base de datos no responde a tiempo."""
        if self._engine is None:
            raise RuntimeError("La base de datos no está configurada")
        async with asyncio.timeout(self._settings.database_timeout_seconds):
            async with self._engine.connect() as conn:
                await conn.execute(text("SELECT 1"))

    async def session(self) -> AsyncIterator[AsyncSession]:
        if self._sessionmaker is None:
            raise RuntimeError("La base de datos no está configurada")
        async with self._sessionmaker() as session:
            yield session
