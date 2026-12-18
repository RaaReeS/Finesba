"""Dependencias compartidas por los endpoints (inyección de dependencias de FastAPI)."""

from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError
from app.core.rate_limit import RateLimiter
from app.core.security import AuthNotConfiguredError, AuthUser, InvalidTokenError, TokenVerifier
from app.db.session import Database
from app.storage.client import StorageClient, StorageUnavailableError

_bearer = HTTPBearer(auto_error=False, description="Token de acceso de Supabase Auth")


class DatabaseUnavailableError(AppError):
    status_code = 503
    code = "database_unavailable"
    message = "El servicio no está disponible temporalmente."


def get_db(request: Request) -> Database:
    db: Database = request.app.state.db
    if not db.configured:
        raise DatabaseUnavailableError()
    return db


async def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> AuthUser:
    verifier: TokenVerifier | None = request.app.state.token_verifier
    if verifier is None:
        raise AuthNotConfiguredError()
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise InvalidTokenError("Debes iniciar sesión para continuar.")
    user = await verifier.verify(credentials.credentials)
    _limiter(request).hit("api", user.id)
    return user


def _limiter(request: Request) -> RateLimiter:
    limiter: RateLimiter = request.app.state.rate_limiter
    return limiter


def rate_limit(category: str) -> Callable[..., Awaitable[None]]:
    """Dependencia: consume además una ficha de una categoría costosa."""

    async def check(request: Request, user: Annotated[AuthUser, Depends(get_current_user)]) -> None:
        _limiter(request).hit(category, user.id)

    return check


CurrentUser = Annotated[AuthUser, Depends(get_current_user)]


async def get_user_session(
    user: CurrentUser, db: Annotated[Database, Depends(get_db)]
) -> AsyncIterator[AsyncSession]:
    """Sesión de base de datos sujeta a RLS con la identidad del usuario."""
    async with db.user_session(user) as session:
        yield session


UserSession = Annotated[AsyncSession, Depends(get_user_session)]


def get_settings_dep(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


SettingsDep = Annotated[Settings, Depends(get_settings_dep)]


def get_storage(request: Request) -> StorageClient:
    storage: StorageClient | None = request.app.state.storage
    if storage is None:
        raise StorageUnavailableError("La subida de documentos no está configurada en el servidor.")
    return storage


Storage = Annotated[StorageClient, Depends(get_storage)]


def get_storage_optional(request: Request) -> StorageClient | None:
    storage: StorageClient | None = request.app.state.storage
    return storage
