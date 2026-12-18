"""Endpoints de la cuenta del usuario autenticado."""

from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.api.deps import CurrentUser, SettingsDep, UserSession, get_db, get_storage_optional
from app.db.session import Database
from app.schemas.ai import AiSettingsOut, AiSettingsUpdate
from app.schemas.me import AccountDeletion, MeOut, ProfileUpdate, SettingsUpdate
from app.services import accounts, ai_settings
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


@router.get("/ai", response_model=AiSettingsOut, summary="Proveedor de IA y consumo")
async def read_ai(user: CurrentUser, session: UserSession, settings: SettingsDep) -> AiSettingsOut:
    """Proveedores disponibles en este servidor, el elegido y el consumo del mes."""
    return await ai_settings.get_ai_settings(session, user, settings)


@router.put("/ai", response_model=AiSettingsOut, summary="Elegir el proveedor de IA")
async def put_ai(
    data: AiSettingsUpdate, user: CurrentUser, session: UserSession, settings: SettingsDep
) -> AiSettingsOut:
    """Un proveedor externo exige `consent: true`; volver a uno local retira el consentimiento."""
    return await ai_settings.update_ai_settings(session, user, settings, data)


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
