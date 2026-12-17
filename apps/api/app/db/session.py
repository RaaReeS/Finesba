"""Conexión a PostgreSQL mediante SQLAlchemy asíncrono (driver asyncpg).

Todas las consultas usan SQLAlchemy con parámetros enlazados: nunca se
construye SQL concatenando cadenas, lo que previene la inyección SQL.

Hay dos tipos de sesión:

* `user_session(user)`: la que usan los endpoints. Cada transacción se ejecuta
  con el rol `authenticated` y los claims del JWT del usuario, así que las
  políticas RLS de PostgreSQL se aplican a todas sus consultas. El contexto se
  fija en el evento `after_begin`, por lo que también cubre transacciones
  posteriores a un commit: es imposible "olvidarse" de activarlo.
* `admin_session()`: conexión privilegiada sin RLS. Solo para operaciones de
  sistema muy concretas (borrado de cuenta, worker de procesamiento).
"""

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from sqlalchemy import event, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import Session, SessionTransaction

from app.core.config import Settings
from app.core.security import AuthUser

_SET_RLS_CONTEXT = text(
    "select set_config('request.jwt.claims', :claims, true), "
    "set_config('role', 'authenticated', true)"
)


class DatabaseNotConfiguredError(RuntimeError):
    pass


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
            raise DatabaseNotConfiguredError()
        async with asyncio.timeout(self._settings.database_timeout_seconds):
            async with self._engine.connect() as conn:
                await conn.execute(text("SELECT 1"))

    def _maker(self) -> async_sessionmaker[AsyncSession]:
        if self._sessionmaker is None:
            raise DatabaseNotConfiguredError()
        return self._sessionmaker

    @asynccontextmanager
    async def user_session(self, user: AuthUser) -> AsyncIterator[AsyncSession]:
        claims = json.dumps(user.claims)

        def _apply_rls(_: Session, __: SessionTransaction, connection: Connection) -> None:
            connection.execute(_SET_RLS_CONTEXT, {"claims": claims})

        async with self._maker()() as session:
            event.listen(session.sync_session, "after_begin", _apply_rls)
            yield session

    @asynccontextmanager
    async def admin_session(self) -> AsyncIterator[AsyncSession]:
        async with self._maker()() as session:
            yield session


async def current_role(session: AsyncSession) -> Any:
    """Útil en tests: devuelve el rol efectivo de la transacción actual."""
    return (await session.execute(text("select current_user"))).scalar_one()
