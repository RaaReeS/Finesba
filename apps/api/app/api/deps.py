"""Dependencias compartidas por los endpoints (inyección de dependencias de FastAPI)."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import AuthNotConfiguredError, AuthUser, InvalidTokenError, TokenVerifier
from app.db.session import Database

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
    return await verifier.verify(credentials.credentials)


CurrentUser = Annotated[AuthUser, Depends(get_current_user)]


async def get_user_session(
    user: CurrentUser, db: Annotated[Database, Depends(get_db)]
) -> AsyncIterator[AsyncSession]:
    """Sesión de base de datos sujeta a RLS con la identidad del usuario."""
    async with db.user_session(user) as session:
        yield session


UserSession = Annotated[AsyncSession, Depends(get_user_session)]
