"""Configuración centralizada de la API.

Todos los valores proceden de variables de entorno (o de un archivo .env en
desarrollo). Ningún secreto tiene valor por defecto: si falta, la funcionalidad
que lo necesita queda desactivada o la aplicación se niega a arrancar.
"""

from decimal import Decimal
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import (
    Field,
    HttpUrl,
    PostgresDsn,
    SecretStr,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from app import __version__

Environment = Literal["development", "test", "production"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    environment: Environment = "development"
    app_version: str = __version__
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # Orígenes autorizados para CORS, separados por comas en la variable de entorno.
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000"]
    )

    # Conexión directa a PostgreSQL (la base de datos de Supabase).
    # Opcional en desarrollo para poder arrancar la API sin base de datos.
    database_url: SecretStr | None = None
    database_pool_size: int = Field(default=5, ge=1, le=50)
    database_timeout_seconds: float = Field(default=3.0, gt=0, le=30)

    # Supabase Auth. Los tokens se verifican con las claves públicas (JWKS): la
    # API no necesita ningún secreto para autenticar usuarios.
    supabase_url: HttpUrl | None = None
    # Emisor esperado en los tokens. Por defecto <SUPABASE_URL>/auth/v1. Se puede
    # fijar aparte cuando la API accede a Supabase por otra URL (p. ej. en Docker).
    supabase_jwt_issuer: str | None = None
    supabase_jwt_audience: str = "authenticated"
    jwks_cache_seconds: int = Field(default=600, ge=30, le=86400)

    # Supabase Storage. La clave secreta solo vive en el servidor de la API: con
    # ella se suben, firman y borran archivos del bucket privado. Sin ella, la
    # subida de documentos queda desactivada (503) y el resto funciona.
    supabase_secret_key: SecretStr | None = None
    # URL de Supabase tal como la ve el navegador, para las URLs firmadas. Solo
    # hace falta si difiere de SUPABASE_URL (p. ej. la API corre en Docker).
    supabase_public_url: HttpUrl | None = None
    storage_bucket: str = "documents"
    signed_url_seconds: int = Field(default=120, ge=10, le=3600)

    # Límites de los documentos subidos (el bucket aplica también 15 MiB).
    max_upload_bytes: int = Field(default=15 * 1024 * 1024, ge=1024, le=15 * 1024 * 1024)
    max_pdf_pages: int = Field(default=50, ge=1, le=500)
    max_image_pixels: int = Field(default=40_000_000, ge=1_000_000, le=200_000_000)

    # Endurecimiento (Fase 12). Límite de peticiones por usuario y minuto (en
    # memoria, por proceso) y tamaño máximo de un cuerpo JSON (las subidas de
    # archivos tienen su propio límite, max_upload_bytes).
    rate_limit_enabled: bool = True
    rate_limit_per_minute: int = Field(default=600, ge=10, le=100_000)
    rate_limit_uploads_per_minute: int = Field(default=60, ge=1, le=10_000)
    rate_limit_exports_per_minute: int = Field(default=20, ge=1, le=10_000)
    rate_limit_assistant_per_minute: int = Field(default=30, ge=1, le=10_000)
    max_json_body_bytes: int = Field(default=1024 * 1024, ge=16 * 1024, le=10 * 1024 * 1024)

    # Modo demostración (Fase 13): cuentas temporales con datos ficticios.
    demo_enabled: bool = True
    demo_ttl_hours: int = Field(default=24, ge=1, le=168)
    demo_max_active: int = Field(default=100, ge=1, le=10_000)
    demo_signups_per_hour: int = Field(default=30, ge=1, le=10_000)
    demo_signups_per_client_per_hour: int = Field(default=3, ge=1, le=100)
    # Documentos por organización demo: los 50 cargados y unos pocos más subidos.
    demo_max_documents: int = Field(default=60, ge=50, le=500)

    # Procesamiento (worker): OCR local con Tesseract y extracción por reglas.
    ocr_language: str = "spa"
    ocr_max_pages: int = Field(default=10, ge=1, le=50)
    ocr_dpi: int = Field(default=300, ge=100, le=400)
    ocr_timeout_seconds: int = Field(default=60, ge=5, le=600)
    worker_poll_seconds: float = Field(default=2.0, gt=0, le=60)
    worker_job_timeout_seconds: int = Field(default=300, ge=10, le=3600)
    worker_stale_after_seconds: int = Field(default=900, ge=60, le=86400)

    # Extracción con IA (Fase 10). Todo es opcional: sin configurar nada, las
    # facturas se leen con reglas (gratis y en local). Un proveedor solo se ofrece
    # si está configurado aquí y el usuario lo elige; los externos, además, solo
    # con su consentimiento explícito.
    #
    # Ollama: modelos locales, sin coste por uso (el documento no sale del servidor).
    ollama_url: HttpUrl | None = None
    ollama_model: str | None = None
    # OpenAI y Gemini: de pago por uso. Se activan solo con clave, modelo y precios
    # (sin precios no se podría calcular el coste ni respetar el límite mensual).
    openai_api_key: SecretStr | None = None
    openai_model: str | None = None
    openai_base_url: HttpUrl = HttpUrl("https://api.openai.com/v1")
    gemini_api_key: SecretStr | None = None
    gemini_model: str | None = None
    gemini_base_url: HttpUrl = HttpUrl("https://generativelanguage.googleapis.com/v1beta")
    # Precios en euros por millón de tokens (consúltalos en la web del proveedor).
    openai_eur_per_mtok_input: Decimal | None = Field(default=None, ge=0, le=1000)
    openai_eur_per_mtok_output: Decimal | None = Field(default=None, ge=0, le=1000)
    gemini_eur_per_mtok_input: Decimal | None = Field(default=None, ge=0, le=1000)
    gemini_eur_per_mtok_output: Decimal | None = Field(default=None, ge=0, le=1000)
    # Límites por organización. Al superarlos, la factura se lee con reglas.
    ai_monthly_budget_eur: Decimal = Field(default=Decimal("5"), ge=0, le=10_000)
    ai_daily_documents: int = Field(default=100, ge=0, le=100_000)
    # Preguntas al asistente interpretadas con IA, al día por organización (Fase 11).
    # Las que se entienden con reglas no cuentan: no tienen coste.
    assistant_daily_questions: int = Field(default=200, ge=0, le=100_000)
    ai_timeout_seconds: float = Field(default=60, gt=0, le=600)
    ai_max_retries: int = Field(default=2, ge=0, le=5)  # reintentos tras el primer intento
    ai_max_input_chars: int = Field(default=24_000, ge=1000, le=200_000)
    ai_max_output_tokens: int = Field(default=2000, ge=256, le=16_000)

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("supabase_secret_key", "openai_api_key", "gemini_api_key", mode="after")
    @classmethod
    def _empty_secret_is_none(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None or not value.get_secret_value():
            return None
        return value

    @field_validator("ollama_model", "openai_model", "gemini_model", mode="before")
    @classmethod
    def _empty_model_is_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("ollama_url", mode="before")
    @classmethod
    def _empty_url_is_none(cls, value: object) -> object:
        return None if value == "" else value

    @field_validator("database_url", mode="after")
    @classmethod
    def _validate_database_url(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None or not value.get_secret_value():
            return None
        # Valida el formato sin exponer el valor en mensajes de error.
        PostgresDsn(value.get_secret_value())
        return value

    @model_validator(mode="after")
    def _production_requirements(self) -> "Settings":
        if self.environment == "production":
            if self.database_url is None:
                raise ValueError("DATABASE_URL es obligatoria en producción")
            if self.supabase_url is None:
                raise ValueError("SUPABASE_URL es obligatoria en producción")
            if self.supabase_secret_key is None:
                raise ValueError("SUPABASE_SECRET_KEY es obligatoria en producción")
            if any(origin == "*" for origin in self.cors_origins):
                raise ValueError("CORS_ORIGINS no puede ser '*' en producción")
        return self

    @property
    def async_database_url(self) -> str | None:
        """URL con el driver asíncrono (asyncpg) que necesita SQLAlchemy."""
        if self.database_url is None:
            return None
        url = self.database_url.get_secret_value()
        for prefix in ("postgresql://", "postgres://"):
            if url.startswith(prefix):
                return "postgresql+asyncpg://" + url.removeprefix(prefix)
        return url

    @property
    def jwks_url(self) -> str | None:
        if self.supabase_url is None:
            return None
        return f"{str(self.supabase_url).rstrip('/')}/auth/v1/.well-known/jwks.json"

    @property
    def jwt_issuer(self) -> str | None:
        if self.supabase_jwt_issuer:
            return self.supabase_jwt_issuer
        if self.supabase_url is None:
            return None
        return f"{str(self.supabase_url).rstrip('/')}/auth/v1"

    @property
    def storage_url(self) -> str | None:
        """Endpoint de Storage para la API (None si falta URL o clave)."""
        if self.supabase_url is None or self.supabase_secret_key is None:
            return None
        return f"{str(self.supabase_url).rstrip('/')}/storage/v1"

    @property
    def storage_public_url(self) -> str | None:
        """Endpoint de Storage tal como lo alcanza el navegador."""
        base = self.supabase_public_url or self.supabase_url
        if base is None:
            return None
        return f"{str(base).rstrip('/')}/storage/v1"

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
