"""Comprobaciones de estado.

- /health/live: el proceso está vivo (para el orquestador de contenedores).
- /health/ready: la API puede atender peticiones (dependencias accesibles).
"""

import logging
from typing import Literal

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel

from app.db.session import Database
from app.storage.client import StorageClient, StorageUnavailableError

router = APIRouter(prefix="/health", tags=["health"])
logger = logging.getLogger(__name__)

CheckStatus = Literal["ok", "error", "disabled"]


class Check(BaseModel):
    status: CheckStatus
    detail: str | None = None


class Readiness(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    environment: str
    checks: dict[str, Check]


class Liveness(BaseModel):
    status: Literal["ok"] = "ok"


@router.get("/live", response_model=Liveness)
async def live() -> Liveness:
    return Liveness()


async def _check_database(db: Database) -> Check:
    if not db.configured:
        return Check(status="disabled", detail="DATABASE_URL no configurada")
    try:
        await db.ping()
    except Exception as exc:
        # El detalle técnico va al log; al cliente solo un mensaje genérico.
        logger.warning("Base de datos no disponible", extra={"error": type(exc).__name__})
        return Check(status="error", detail="No se puede conectar con la base de datos")
    return Check(status="ok")


async def _check_storage(storage: StorageClient | None) -> Check:
    if storage is None:
        return Check(status="disabled", detail="Storage no configurado")
    try:
        await storage.check_bucket()
    except StorageUnavailableError:
        return Check(status="error", detail="No se puede acceder al almacenamiento")
    return Check(status="ok")


@router.get(
    "/ready",
    response_model=Readiness,
    responses={503: {"model": Readiness, "description": "Alguna dependencia no responde"}},
)
async def ready(request: Request, response: Response) -> Readiness:
    settings = request.app.state.settings
    checks = {
        "PostgreSQL": await _check_database(request.app.state.db),
        "Almacenamiento": await _check_storage(request.app.state.storage),
    }
    degraded = any(check.status == "error" for check in checks.values())
    if degraded:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return Readiness(
        status="degraded" if degraded else "ok",
        version=settings.app_version,
        environment=settings.environment,
        checks=checks,
    )
