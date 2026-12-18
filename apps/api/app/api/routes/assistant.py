"""Asistente de preguntas sobre las facturas (Fase 11)."""

from fastapi import APIRouter, Depends, Request

from app.api.deps import CurrentUser, SettingsDep, UserSession, rate_limit
from app.extraction.llm.providers import LlmFactory
from app.schemas.assistant import AssistantAnswerOut, AssistantQuestion
from app.services import assistant

router = APIRouter(prefix="/v1/assistant", tags=["asistente"])


def _llm(request: Request) -> LlmFactory | None:
    factory: LlmFactory | None = getattr(request.app.state, "llm", None)
    return factory


@router.post(
    "/ask",
    response_model=AssistantAnswerOut,
    summary="Preguntar al asistente",
    dependencies=[Depends(rate_limit("assistant"))],
)
async def ask(
    data: AssistantQuestion,
    request: Request,
    user: CurrentUser,
    session: UserSession,
    settings: SettingsDep,
) -> AssistantAnswerOut:
    """Responde con una función fija del backend; nunca con consultas generadas.

    Cualquier miembro puede preguntar (es una lectura). La pregunta no se guarda:
    solo qué función respondió, con qué se interpretó y lo que costó.
    """
    return await assistant.ask(session, user, settings, _llm(request), data.question)
