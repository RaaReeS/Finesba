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
            cors_origins="*",
        )
