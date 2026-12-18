"""Proveedor de IA de cada persona: elección, consentimiento y consumo.

El consentimiento para un proveedor externo se pide cada vez que se elige uno, y
se retira al volver a un proveedor local: así nunca queda un consentimiento viejo
«olvidado». La base de datos impide además un proveedor externo sin fecha de
consentimiento (`external_ai_requires_consent`).
"""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, NotFoundError
from app.core.security import AuthUser
from app.db.models import UserSettings
from app.demo.guard import ensure_not_demo, is_demo_org
from app.extraction.llm.providers import catalog
from app.schemas.ai import AiProviderOut, AiSettingsOut, AiSettingsUpdate, AiUsageOut
from app.services import audit
from app.services.ai_usage import ai_usage
from app.services.documents import _active_org

CENTS4 = Decimal("0.0001")


class AiProviderUnavailableError(AppError):
    status_code = 422
    code = "ai_provider_unavailable"
    message = "Ese proveedor de IA no está configurado en este servidor."


class ConsentRequiredError(AppError):
    status_code = 422
    code = "consent_required"
    message = (
        "Para usar un proveedor externo tienes que aceptar que se le envíe el texto "
        "de tus facturas."
    )


def _providers(settings: Settings) -> list[AiProviderOut]:
    rules = AiProviderOut(
        id="rules", label="Reglas (incluido)", external=False, available=True, model=None
    )
    out = [rules]
    for info in catalog(settings).values():
        out.append(
            AiProviderOut(
                id=info.id,
                label=info.label,
                external=info.external,
                available=info.configured,
                model=info.model if info.configured else None,
                eur_per_mtok_input=str(info.eur_per_mtok_input) if info.external else None,
                eur_per_mtok_output=str(info.eur_per_mtok_output) if info.external else None,
            )
        )
    return out


async def _usage(session: AsyncSession, user: AuthUser, settings: Settings) -> AiUsageOut:
    usage = await ai_usage(session, await _active_org(session, user, write=False))
    return AiUsageOut(
        documents_today=usage.documents_today,
        daily_limit=settings.ai_daily_documents,
        documents_month=usage.documents_month,
        questions_month=usage.questions_month,
        cost_month_eur=str(usage.cost_month.quantize(CENTS4)),
        budget_eur=str(settings.ai_monthly_budget_eur.quantize(Decimal("0.01"))),
    )


async def _row(session: AsyncSession, user: AuthUser) -> UserSettings:
    row = await session.get(UserSettings, uuid.UUID(user.id))
    if row is None:
        raise NotFoundError("No se han encontrado tus preferencias.")
    return row


async def get_ai_settings(
    session: AsyncSession, user: AuthUser, settings: Settings
) -> AiSettingsOut:
    row = await _row(session, user)
    demo = await is_demo_org(session, await _active_org(session, user, write=False))
    return AiSettingsOut(
        provider=row.ai_provider,
        consent_at=row.external_ai_consent_at,
        demo=demo,
        providers=_providers(settings),
        usage=await _usage(session, user, settings),
    )


async def update_ai_settings(
    session: AsyncSession, user: AuthUser, settings: Settings, data: AiSettingsUpdate
) -> AiSettingsOut:
    row = await _row(session, user)
    if data.provider != "rules":
        await ensure_not_demo(
            session,
            await _active_org(session, user, write=False),
            "En la demostración solo se usan reglas: no se envía nada a servicios de IA.",
        )
        info = catalog(settings)[data.provider]
        if not info.configured:
            raise AiProviderUnavailableError()
        if info.external and not data.consent:
            raise ConsentRequiredError()
        external = info.external
    else:
        external = False
    previous = row.ai_provider
    row.ai_provider = data.provider
    row.external_ai_consent_at = datetime.now(UTC) if external else None
    audit.record(
        session,
        actor_id=uuid.UUID(user.id),
        action="settings.ai_provider_changed",
        entity_type="user_settings",
        entity_id=uuid.UUID(user.id),
        changes={"from": previous, "to": data.provider, "external_consent": external},
    )
    await session.commit()
    await session.refresh(row)
    return await get_ai_settings(session, user, settings)
