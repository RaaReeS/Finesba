"""Restricciones de las organizaciones demo (sin dependencias de otros servicios)."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError
from app.db.models import Document, Organization


class DemoRestrictedError(AppError):
    status_code = 403
    code = "demo_restricted"
    message = "Esta acción no está disponible en la demostración."


async def is_demo_org(session: AsyncSession, org_id: uuid.UUID) -> bool:
    return bool(await session.scalar(select(Organization.is_demo).where(Organization.id == org_id)))


async def ensure_not_demo(session: AsyncSession, org_id: uuid.UUID, message: str) -> None:
    if await is_demo_org(session, org_id):
        raise DemoRestrictedError(message)


async def check_demo_upload(session: AsyncSession, settings: Settings, org_id: uuid.UUID) -> None:
    if not await is_demo_org(session, org_id):
        return
    count = await session.scalar(
        select(func.count()).select_from(Document).where(Document.organization_id == org_id)
    )
    if (count or 0) >= settings.demo_max_documents:
        raise DemoRestrictedError(
            f"En la demostración se pueden tener hasta {settings.demo_max_documents} documentos."
        )
