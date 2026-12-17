import pytest
from pydantic import ValidationError

from tests.conftest import make_settings


def test_cors_origins_parsed_from_comma_separated_string() -> None:
    settings = make_settings(cors_origins="http://a.test, http://b.test")
    assert settings.cors_origins == ["http://a.test", "http://b.test"]


def test_database_url_converted_to_asyncpg_driver() -> None:
    settings = make_settings(database_url="postgresql://u:p@localhost:5432/db")
    assert settings.async_database_url == "postgresql+asyncpg://u:p@localhost:5432/db"


def test_secret_database_url_not_shown_in_repr() -> None:
    settings = make_settings(database_url="postgresql://u:supersecreto@localhost/db")
    assert "supersecreto" not in repr(settings)


def test_invalid_database_url_rejected() -> None:
    with pytest.raises(ValidationError):
        make_settings(database_url="mysql://u:p@localhost/db")


def test_production_requires_database() -> None:
    with pytest.raises(ValidationError, match="DATABASE_URL"):
        make_settings(environment="production")


def test_production_rejects_wildcard_cors() -> None:
    with pytest.raises(ValidationError, match="CORS"):
        make_settings(
            environment="production",
            database_url="postgresql://u:p@db/x",
            supabase_url="https://x.supabase.co",
            supabase_secret_key="sb_secret_x",
            cors_origins="*",
        )


def test_production_requires_supabase() -> None:
    with pytest.raises(ValidationError, match="SUPABASE_URL"):
        make_settings(environment="production", database_url="postgresql://u:p@db/x")


def test_jwt_issuer_derived_from_supabase_url() -> None:
    settings = make_settings(supabase_url="http://127.0.0.1:55321")
    assert settings.jwt_issuer == "http://127.0.0.1:55321/auth/v1"
    assert settings.jwks_url == "http://127.0.0.1:55321/auth/v1/.well-known/jwks.json"


def test_production_requires_storage_secret() -> None:
    with pytest.raises(ValidationError, match="SUPABASE_SECRET_KEY"):
        make_settings(
            environment="production",
            database_url="postgresql://u:p@db/x",
            supabase_url="https://x.supabase.co",
        )


def test_storage_disabled_without_secret_and_public_url_override() -> None:
    settings = make_settings(supabase_url="http://host.docker.internal:55321")
    assert settings.storage_url is None
    settings = make_settings(
        supabase_url="http://host.docker.internal:55321",
        supabase_public_url="http://127.0.0.1:55321",
        supabase_secret_key="sb_secret_x",
    )
    assert settings.storage_url == "http://host.docker.internal:55321/storage/v1"
    assert settings.storage_public_url == "http://127.0.0.1:55321/storage/v1"
    assert "sb_secret_x" not in repr(settings)


def test_empty_secret_key_means_not_configured() -> None:
    assert make_settings(supabase_secret_key="").supabase_secret_key is None
