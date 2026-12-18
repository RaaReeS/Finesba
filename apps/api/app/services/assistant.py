"""Asistente: interpreta la pregunta, ejecuta una función fija y registra el uso.

Orden, del más barato y privado al menos:
1. Reglas. Si entienden la pregunta, se responde sin IA (gratis, nada sale).
2. Si no, y la persona eligió un modelo (con consentimiento si es externo, dentro
   de los límites), el modelo elige función y periodo viendo solo la pregunta.
3. Si tampoco, se explica qué se puede preguntar.

Las cifras salen siempre de las funciones de `app.assistant.tools`, con la sesión
de la persona (RLS): el asistente no puede ver nada que ella no pueda ver.
"""

import logging
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import cast

from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant.router import Route, route_with_llm, route_with_rules
from app.assistant.tools import ToolAnswer, run_tool
from app.core.config import Settings
from app.core.security import AuthUser
from app.db.models import AssistantQuery, UserSettings
from app.domain.dates import local_today
from app.extraction.llm.clients import LlmError
from app.extraction.llm.providers import AiProvider, LlmFactory, catalog, cost_eur, estimate_cost
from app.schemas.assistant import (
    AssistantAnswerOut,
    FigureOut,
    PeriodOut,
    ReferenceOut,
)
from app.services.ai_usage import ai_usage
from app.services.documents import _active_org

log = logging.getLogger(__name__)

SUGGESTIONS = [
    "¿Cuánto he gastado este mes?",
    "¿Qué facturas tengo pendientes de pago?",
    "¿Qué facturas vencen esta semana?",
    "¿Qué proveedor me ha costado más este año?",
    "¿Cuánto IVA soportado tengo este trimestre?",
    "¿Qué categorías han aumentado respecto al mes pasado?",
]


@dataclass
class Interpretation:
    route: Route | None
    engine: AiProvider = "rules"
    requested: AiProvider = "rules"
    fallback_reason: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    cost: Decimal = Decimal(0)


async def _interpret(
    session: AsyncSession,
    user: AuthUser,
    org_id: uuid.UUID,
    settings: Settings,
    llm: LlmFactory | None,
    question: str,
) -> Interpretation:
    today = local_today()
    prefs = await session.get(UserSettings, uuid.UUID(user.id))
    requested = cast(AiProvider, prefs.ai_provider if prefs else "rules")
    route = route_with_rules(question, today)
    if route is not None or requested == "rules":
        return Interpretation(route, requested=requested)

    info = catalog(settings)[requested]
    if not info.configured or llm is None:
        return Interpretation(None, requested=requested, fallback_reason="not_configured")
    if info.external and (prefs is None or prefs.external_ai_consent_at is None):
        return Interpretation(None, requested=requested, fallback_reason="no_consent")
    usage = await ai_usage(session, org_id)
    if usage.questions_today >= settings.assistant_daily_questions:
        return Interpretation(None, requested=requested, fallback_reason="daily_limit")
    estimate = estimate_cost(info, len(question) + 2000, settings.ai_max_output_tokens)
    if estimate > 0 and usage.cost_month + estimate > settings.ai_monthly_budget_eur:
        return Interpretation(None, requested=requested, fallback_reason="budget")

    try:
        result = await route_with_llm(llm(info.id), question, today)
    except LlmError as exc:
        log.warning(
            "assistant_llm_failed",
            extra={"provider": info.id, "reason": exc.reason, "organization_id": str(org_id)},
        )
        return Interpretation(None, requested=requested, fallback_reason=exc.reason)
    reply = result.reply
    cost = (
        cost_eur(info, reply.input_tokens, reply.output_tokens)
        if reply.input_tokens is not None and reply.output_tokens is not None
        else estimate_cost(info, result.prompt_chars, settings.ai_max_output_tokens)
    )
    return Interpretation(
        result.route,
        engine=info.id,
        requested=requested,
        input_tokens=reply.input_tokens,
        output_tokens=reply.output_tokens,
        cost=cost,
    )


def _out(
    question: str, tool: str | None, answer: ToolAnswer, how: Interpretation, suggestions: list[str]
) -> AssistantAnswerOut:
    period = answer.period
    return AssistantAnswerOut(
        question=question,
        tool=tool,
        text=answer.text,
        period=PeriodOut(start=period.start, end=period.end, label=period.label)
        if period
        else None,
        figures=[FigureOut(label=f.label, value=f.value) for f in answer.figures],
        references=[
            ReferenceOut(
                id=r.invoice_id,
                supplier_name=r.supplier_name,
                invoice_number=r.invoice_number,
                issue_date=r.issue_date,
                due_date=r.due_date,
                total=r.total,
                currency=r.currency,
            )
            for r in answer.references
        ],
        total_references=answer.total_references,
        notes=answer.notes,
        suggestions=suggestions,
        engine=how.engine,
        requested_engine=how.requested,
        fallback_reason=how.fallback_reason,
    )


async def ask(
    session: AsyncSession,
    user: AuthUser,
    settings: Settings,
    llm: LlmFactory | None,
    question: str,
) -> AssistantAnswerOut:
    org_id = await _active_org(session, user, write=False)
    how = await _interpret(session, user, org_id, settings, llm, question)
    if how.route is None:
        tool = None
        answer = ToolAnswer(
            text=(
                "No he entendido la pregunta. Puedo responder sobre gastos, pagos "
                "pendientes, vencimientos, proveedores, IVA soportado, categorías que "
                "suben y facturas por revisar."
            ),
            period=None,
        )
        suggestions = SUGGESTIONS
    else:
        tool = how.route.tool
        answer = await run_tool(session, org_id, how.route.tool, how.route.period, local_today())
        suggestions = []
    session.add(
        AssistantQuery(
            organization_id=org_id,
            user_id=uuid.UUID(user.id),
            tool=tool or "none",
            engine=how.engine,
            fallback_reason=how.fallback_reason,
            input_tokens=how.input_tokens,
            output_tokens=how.output_tokens,
            cost_eur=how.cost,
        )
    )
    await session.commit()
    return _out(question, tool, answer, how, suggestions)
