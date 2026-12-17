"""Endpoints de la cuenta del usuario autenticado."""

from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.api.deps import CurrentUser, UserSession, get_db, get_storage_optional
from app.db.session import Database
from app.schemas.me import AccountDeletion, MeOut, ProfileUpdate, SettingsUpdate
from app.services import accounts
from app.storage.client import StorageClient

router = APIRouter(prefix="/v1/me", tags=["cuenta"])


@router.get("", response_model=MeOut, summary="Datos de la cuenta actual")
async def read_me(user: CurrentUser, session: UserSession) -> MeOut:
    return await accounts.get_me(session, user)


@router.patch("/profile", response_model=MeOut, summary="Actualizar el perfil")
async def patch_profile(data: ProfileUpdate, user: CurrentUser, session: UserSession) -> MeOut:
    return await accounts.update_profile(session, user, data)


@router.patch("/settings", response_model=MeOut, summary="Actualizar preferencias")
async def patch_settings(data: SettingsUpdate, user: CurrentUser, session: UserSession) -> MeOut:
    return await accounts.update_settings(session, user, data)


@router.delete(
    "",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar la cuenta y sus datos",
    description='Irreversible. Requiere enviar `{"confirmation": "ELIMINAR"}`.',
)
async def delete_me(
    _: AccountDeletion,
    user: CurrentUser,
    db: Annotated[Database, Depends(get_db)],
    storage: Annotated[StorageClient | None, Depends(get_storage_optional)],
) -> None:
    await accounts.delete_account(db, storage, user)
