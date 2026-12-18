"""Modo demostración (Fase 13): alta de una cuenta temporal con datos ficticios."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request, status
from pydantic import BaseModel

from app.api.deps import SettingsDep, get_db, get_storage_optional
from app.db.session import Database
from app.demo.service import create_demo_account
from app.storage.client import StorageClient

router = APIRouter(prefix="/v1/demo", tags=["demo"])


class DemoSessionOut(BaseModel):
    email: str
    password: str
    expires_at: datetime


@router.post(
    "/sessions",
    status_code=status.HTTP_201_CREATED,
    response_model=DemoSessionOut,
    summary="Crear una cuenta de demostración",
)
async def create_session(
    request: Request,
    settings: SettingsDep,
    db: Annotated[Database, Depends(get_db)],
    storage: Annotated[StorageClient | None, Depends(get_storage_optional)],
    x_client_ip: Annotated[str | None, Header(max_length=100)] = None,
) -> DemoSessionOut:
    """Crea una cuenta temporal con 15 proveedores y 50 facturas ficticias.

    Lo llama el servidor de la web (que inicia la sesión con estas credenciales;
    nunca llegan al navegador). `X-Client-IP` identifica al visitante para el
    límite de altas: solo se guarda un resumen no reversible.
    Límites: 503 `demo_busy` (demasiadas activas), 429 `demo_rate_limited`.
    """
    account = await create_demo_account(db, storage, settings, request.app.state.http, x_client_ip)
    return DemoSessionOut(
        email=account.email, password=account.password, expires_at=account.expires_at
    )
