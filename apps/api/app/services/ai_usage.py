"""Consumo de IA de una organización: facturas leídas y preguntas al asistente.

Un único presupuesto mensual cubre las dos cosas. Fechas en hora de España.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, time
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.dates import MADRID, local_today

_USAGE = text(
    """
    with docs as (
      select count(*) filter (where created_at >= :day) as today, count(*) as month,
             coalesce(sum(cost_eur), 0) as spent
        from extraction_results
       where organization_id = :o and provider <> 'rules' and created_at >= :month
    ), questions as (
      select count(*) filter (where created_at >= :day) as today, count(*) as month,
             coalesce(sum(cost_eur), 0) as spent
        from assistant_queries
       where organization_id = :o and engine <> 'rules' and created_at >= :month
    )
    select docs.today as documents_today, docs.month as documents_month,
           questions.today as questions_today, questions.month as questions_month,
           docs.spent + questions.spent as spent
      from docs, questions
    """
)


@dataclass(frozen=True)
class AiUsage:
    documents_today: int
    documents_month: int
    questions_today: int
    questions_month: int
    cost_month: Decimal


async def ai_usage(session: AsyncSession, org_id: uuid.UUID) -> AiUsage:
    today = local_today()
    day = datetime.combine(today, time.min, tzinfo=MADRID)
    month = datetime.combine(today.replace(day=1), time.min, tzinfo=MADRID)
    row = (await session.execute(_USAGE, {"o": org_id, "day": day, "month": month})).one()
    return AiUsage(
        documents_today=row.documents_today,
        documents_month=row.documents_month,
        questions_today=row.questions_today,
        questions_month=row.questions_month,
        cost_month=Decimal(row.spent),
    )
