"""Configuración centralizada de la API.

Todos los valores proceden de variables de entorno (o de un archivo .env en
desarrollo). Ningún secreto tiene valor por defecto: si falta, la funcionalidad
que lo necesita queda desactivada o la aplicación se niega a arrancar.
"""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, PostgresDsn, SecretStr, field_validator, model_validator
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

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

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
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
