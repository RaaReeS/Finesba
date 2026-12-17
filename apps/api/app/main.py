"""Punto de entrada de la API (patrón application factory).

`create_app()` recibe la configuración como parámetro, lo que permite crear
instancias aisladas en los tests sin depender de variables de entorno globales.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import documents, health, me
from app.core.config import Settings, get_settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.core.security import JwksCache, TokenVerifier
from app.db.session import Database
from app.storage.client import StorageClient


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)
    db = Database(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        db.connect()
        app.state.storage = build_storage(settings)
        yield
        if app.state.storage is not None:
            await app.state.storage.aclose()
        await db.disconnect()

    app = FastAPI(
        title="Finesba API",
        version=settings.app_version,
        description="API para extraer, validar y analizar facturas.",
        lifespan=lifespan,
        # La documentación interactiva no se publica en producción.
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None if settings.is_production else "/redoc",
        openapi_url=None if settings.is_production else "/openapi.json",
    )
    app.state.settings = settings
    app.state.db = db
    app.state.storage = None  # se crea en el arranque (lifespan)
    app.state.token_verifier = build_token_verifier(settings)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )
    # Se añade el último para ser el más externo: envuelve también las respuestas de CORS.
    app.add_middleware(RequestContextMiddleware, enable_hsts=settings.is_production)

    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(me.router)
    app.include_router(documents.router)
    return app


def build_token_verifier(settings: Settings) -> TokenVerifier | None:
    if settings.jwks_url is None or settings.jwt_issuer is None:
        return None
    jwks = JwksCache(settings.jwks_url, ttl_seconds=settings.jwks_cache_seconds)
    return TokenVerifier(jwks, issuer=settings.jwt_issuer, audience=settings.supabase_jwt_audience)


def build_storage(settings: Settings) -> StorageClient | None:
    key = settings.supabase_secret_key
    if settings.storage_url is None or settings.storage_public_url is None or key is None:
        return None
    return StorageClient(
        base_url=settings.storage_url,
        public_url=settings.storage_public_url,
        secret_key=key.get_secret_value(),
        bucket=settings.storage_bucket,
    )


app = create_app()
