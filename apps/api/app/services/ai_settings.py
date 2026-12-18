"""Proveedor de IA de cada persona: elección, consentimiento y consumo.

El consentimiento para un proveedor externo se pide cada vez que se elige uno, y
se retira al volver a un proveedor local: así nunca queda un consentimiento viejo
«olvidado». La base de datos impide además un proveedor externo sin fecha de
consentimiento (`external_ai_requires_consent`).
"""

import uuid
from datetime import UTC, datetime, time
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, NotFoundError
from app.core.security import AuthUser
from app.db.models import UserSettings
from app.domain.dates import MADRID, local_today
from app.extraction.llm.providers import catalog
from app.schemas.ai import AiProviderOut, AiSettingsOut, AiSettingsUpdate, AiUsageOut
from app.services import audit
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
    org_id = await _active_org(session, user, write=False)
    today = local_today()
    day_start = datetime.combine(today, time.min, tzinfo=MADRID)
    month_start = datetime.combine(today.replace(day=1), time.min, tzinfo=MADRID)
    row = (
        await session.execute(
            text(
                "select count(*) filter (where created_at >= :day) as today, count(*) as month, "
                "coalesce(sum(cost_eur), 0) as spent from extraction_results "
                "where organization_id = :o and provider <> 'rules' and created_at >= :month"
            ),
            {"o": org_id, "day": day_start, "month": month_start},
        )
    ).one()
    return AiUsageOut(
        documents_today=row.today,
        daily_limit=settings.ai_daily_documents,
        documents_month=row.month,
        cost_month_eur=str(Decimal(row.spent).quantize(CENTS4)),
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
    return AiSettingsOut(
        provider=row.ai_provider,
        consent_at=row.external_ai_consent_at,
        providers=_providers(settings),
        usage=await _usage(session, user, settings),
    )


async def update_ai_settings(
    session: AsyncSession, user: AuthUser, settings: Settings, data: AiSettingsUpdate
) -> AiSettingsOut:
    row = await _row(session, user)
    if data.provider != "rules":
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
