"""Punto de entrada de la API (patrón application factory).

`create_app()` recibe la configuración como parámetro, lo que permite crear
instancias aisladas en los tests sin depender de variables de entorno globales.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx2 as httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    assistant,
    catalog,
    dashboard,
    demo,
    documents,
    exports,
    health,
    invoices,
    me,
)
from app.core.config import Settings, get_settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import BodySizeLimitMiddleware, RequestContextMiddleware
from app.core.rate_limit import RateLimiter
from app.core.security import JwksCache, TokenVerifier
from app.db.session import Database
from app.extraction.llm.providers import build_client
from app.pipeline.render import PageCache
from app.storage.client import storage_from_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)
    db = Database(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        db.connect()
        app.state.storage = storage_from_settings(settings)
        # Cliente HTTP para los proveedores de IA del asistente (sin redirecciones).
        http = httpx.AsyncClient(follow_redirects=False)
        app.state.http = http
        if app.state.llm is None:  # las pruebas pueden haber puesto uno simulado
            app.state.llm = lambda provider: build_client(provider, settings, http)
        yield
        await http.aclose()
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
    app.state.llm = None  # también; las pruebas lo sustituyen por un modelo simulado
    app.state.page_cache = PageCache()
    app.state.rate_limiter = RateLimiter(
        {
            "api": settings.rate_limit_per_minute,
            "upload": settings.rate_limit_uploads_per_minute,
            "export": settings.rate_limit_exports_per_minute,
            "assistant": settings.rate_limit_assistant_per_minute,
        },
        enabled=settings.rate_limit_enabled,
    )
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
    app.add_middleware(
        BodySizeLimitMiddleware,
        max_bytes=settings.max_json_body_bytes,
        exempt={("POST", "/v1/documents")},
    )
    app.add_middleware(RequestContextMiddleware, enable_hsts=settings.is_production)

    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(me.router)
    app.include_router(invoices.router)
    app.include_router(catalog.router)
    app.include_router(dashboard.router)
    app.include_router(exports.router)
    app.include_router(documents.router)
    app.include_router(assistant.router)
    app.include_router(demo.router)
    return app


def build_token_verifier(settings: Settings) -> TokenVerifier | None:
    if settings.jwks_url is None or settings.jwt_issuer is None:
        return None
    jwks = JwksCache(settings.jwks_url, ttl_seconds=settings.jwks_cache_seconds)
    return TokenVerifier(jwks, issuer=settings.jwt_issuer, audience=settings.supabase_jwt_audience)


app = create_app()
