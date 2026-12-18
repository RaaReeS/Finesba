"""Casos de uso de la cuenta del usuario: consultar, actualizar y eliminar.

Las consultas se ejecutan en una sesión con RLS, así que aunque se omitiera un
filtro por usuario, PostgreSQL solo devolvería filas propias. Aun así filtramos
explícitamente: la autorización no debe depender de una sola capa.
"""

import logging
import uuid

from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.core.security import AuthUser
from app.db.models import Organization, OrganizationMember, Profile, UserSettings
from app.db.session import Database
from app.schemas.me import (
    MeOut,
    OrganizationOut,
    ProfileOut,
    ProfileUpdate,
    SettingsOut,
    SettingsUpdate,
)
from app.services import audit
from app.storage.client import StorageClient, StorageUnavailableError

logger = logging.getLogger(__name__)


class SoleOwnerError(ConflictError):
    code = "sole_owner_of_shared_organization"
    message = (
        "Eres el único propietario de una organización con más miembros. "
        "Transfiere la propiedad antes de eliminar tu cuenta."
    )


async def get_me(session: AsyncSession, user: AuthUser) -> MeOut:
    user_id = uuid.UUID(user.id)
    profile = await session.get(Profile, user_id)
    settings = await session.get(UserSettings, user_id)
    if profile is None or settings is None:
        # Solo ocurre si el trigger de alta falló o la cuenta se está eliminando.
        raise NotFoundError("No se ha encontrado tu perfil.")

    rows = await session.execute(
        select(Organization, OrganizationMember.role)
        .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
        .where(OrganizationMember.user_id == user_id)
        .order_by(Organization.is_personal.desc(), Organization.name)
    )
    organizations = [
        OrganizationOut(
            id=org.id,
            name=org.name,
            role=role,
            is_personal=org.is_personal,
            is_demo=org.is_demo,
            demo_expires_at=org.demo_expires_at,
        )
        for org, role in rows.all()
    ]
    return MeOut(
        id=user_id,
        email=user.email,
        profile=ProfileOut(
            full_name=profile.full_name, default_organization_id=profile.default_organization_id
        ),
        settings=SettingsOut(
            theme=settings.theme,
            locale=settings.locale,
            currency=settings.currency,
            email_notifications=settings.email_notifications,
            ai_provider=settings.ai_provider,
        ),
        organizations=organizations,
    )


async def update_profile(session: AsyncSession, user: AuthUser, data: ProfileUpdate) -> MeOut:
    user_id = uuid.UUID(user.id)
    profile = await session.get(Profile, user_id)
    if profile is None:
        raise NotFoundError("No se ha encontrado tu perfil.")
    changed = data.model_dump(exclude_unset=True)
    for field, value in changed.items():
        setattr(profile, field, value)
    if changed:
        audit.record(
            session,
            actor_id=user_id,
            action="profile.updated",
            entity_type="profile",
            entity_id=user_id,
            changes={"fields": sorted(changed)},
        )
        await session.commit()
    return await get_me(session, user)


async def update_settings(session: AsyncSession, user: AuthUser, data: SettingsUpdate) -> MeOut:
    user_id = uuid.UUID(user.id)
    settings = await session.get(UserSettings, user_id)
    if settings is None:
        raise NotFoundError("No se han encontrado tus preferencias.")
    changed = {k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None}
    for field, value in changed.items():
        setattr(settings, field, value)
    if changed:
        audit.record(
            session,
            actor_id=user_id,
            action="settings.updated",
            entity_type="user_settings",
            entity_id=user_id,
            changes={"fields": sorted(changed)},
        )
        await session.commit()
    return await get_me(session, user)


async def delete_account(
    db: Database, storage: StorageClient | None, user: AuthUser
) -> list[uuid.UUID]:
    """Elimina la cuenta y todos los datos de sus organizaciones no compartidas.

    Usa la conexión privilegiada porque borra en auth.users; toda la operación
    es una única transacción en PostgreSQL (o se borra todo o nada).
    Después borra de Storage los archivos de las organizaciones eliminadas.
    Storage no participa en la transacción: si falla, la cuenta ya no existe y
    los archivos quedan inaccesibles (nadie puede firmar URLs para ellos); se
    registra el error para borrarlos manualmente.
    """
    async with db.admin_session() as session:
        try:
            result = await session.execute(
                text("select * from private.delete_user_account(:uid)"),
                {"uid": uuid.UUID(user.id)},
            )
            deleted = [row[0] for row in result.all()]
            await session.commit()
        except DBAPIError as exc:
            await session.rollback()
            if "sole_owner_of_shared_organization" in str(exc.orig):
                raise SoleOwnerError() from exc
            raise
    logger.info("Cuenta eliminada", extra={"organizations_deleted": len(deleted)})
    await purge_organization_files(storage, deleted)
    return deleted


async def purge_organization_files(
    storage: StorageClient | None, organization_ids: list[uuid.UUID]
) -> None:
    if storage is None:
        if organization_ids:
            logger.warning("Storage no configurado: no se han borrado archivos de la cuenta")
        return
    for org_id in organization_ids:
        try:
            removed = await storage.remove_folder(str(org_id))
        except StorageUnavailableError:
            logger.error("Archivos pendientes de borrar", extra={"organization": str(org_id)})
            continue
        logger.info("Archivos eliminados", extra={"organization": str(org_id), "files": removed})
