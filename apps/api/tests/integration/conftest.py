"""Fixtures de integración contra Supabase local (`npx supabase start`).

Necesitan las claves locales en el entorno (ver README):
  SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, SUPABASE_SECRET_KEY, DATABASE_URL
Si no están o Supabase no responde, los tests se omiten (no se dan por superados).
"""

import os
import secrets
import uuid
from collections.abc import AsyncIterator, Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx2 as httpx
import pytest
from dotenv import dotenv_values
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.security import AuthUser
from app.db.session import Database
from app.main import create_app
from app.storage.client import StorageClient, storage_from_settings
from tests.conftest import make_settings

# Lee apps/api/.env como respaldo, sin modificar os.environ (no contamina otros tests).
_FILE_ENV = dotenv_values(Path(__file__).resolve().parents[2] / ".env")


def _env(key: str, default: str = "") -> str:
    return os.getenv(key) or _FILE_ENV.get(key) or default


SUPABASE_URL = _env("SUPABASE_URL", "http://127.0.0.1:55321")
DATABASE_URL = _env("DATABASE_URL", "postgresql://postgres:postgres@127.0.0.1:55322/postgres")
PUBLISHABLE_KEY = _env("SUPABASE_PUBLISHABLE_KEY", "")
SECRET_KEY = _env("SUPABASE_SECRET_KEY", "")


def _supabase_available() -> bool:
    if not (PUBLISHABLE_KEY and SECRET_KEY):
        return False
    try:
        return (
            httpx.get(
                f"{SUPABASE_URL}/auth/v1/health", timeout=2, headers={"apikey": PUBLISHABLE_KEY}
            ).status_code
            == 200
        )
    except httpx.HTTPError:
        return False


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    integration = [item for item in items if "integration" in item.path.parts]
    for item in integration:
        item.add_marker(pytest.mark.integration)
    if integration and not _supabase_available():
        skip = pytest.mark.skip(reason="Supabase local no disponible o faltan claves en el entorno")
        for item in integration:
            item.add_marker(skip)


@dataclass
class SbUser:
    id: str
    email: str
    password: str
    token: str
    claims_user: AuthUser

    @property
    def uuid(self) -> uuid.UUID:
        return uuid.UUID(self.id)

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}


def _admin_headers() -> dict[str, str]:
    return {"apikey": SECRET_KEY, "Content-Type": "application/json"}


def _create_user(full_name: str) -> SbUser:
    email = f"test-{secrets.token_hex(6)}@finesba.test"
    password = f"Pw-{secrets.token_urlsafe(12)}A1"
    r = httpx.post(
        f"{SUPABASE_URL}/auth/v1/admin/users",
        headers=_admin_headers(),
        json={
            "email": email,
            "password": password,
            "email_confirm": True,
            "user_metadata": {"full_name": full_name},
        },
        timeout=10,
    )
    r.raise_for_status()
    user_id = r.json()["id"]
    r = httpx.post(
        f"{SUPABASE_URL}/auth/v1/token?grant_type=password",
        headers={"apikey": PUBLISHABLE_KEY, "Content-Type": "application/json"},
        json={"email": email, "password": password},
        timeout=10,
    )
    r.raise_for_status()
    token = r.json()["access_token"]
    import jwt  # solo para leer los claims del token ya emitido por Supabase

    claims: dict[str, Any] = jwt.decode(token, options={"verify_signature": False})
    return SbUser(user_id, email, password, token, AuthUser(user_id, email, claims))


def _delete_user(user_id: str) -> None:
    httpx.delete(
        f"{SUPABASE_URL}/auth/v1/admin/users/{user_id}", headers=_admin_headers(), timeout=10
    )


@pytest.fixture
def make_user() -> Iterator[Callable[[str], SbUser]]:
    created: list[str] = []

    def factory(full_name: str = "Usuaria de prueba") -> SbUser:
        user = _create_user(full_name)
        created.append(user.id)
        return user

    yield factory
    for user_id in created:
        _delete_user(user_id)  # idempotente: si el test ya la borró, devuelve 404


@pytest.fixture
def api() -> Iterator[TestClient]:
    with TestClient(create_app(integration_settings())) as client:
        yield client


def integration_settings(**overrides: object) -> Settings:
    return make_settings(
        database_url=DATABASE_URL,
        supabase_url=SUPABASE_URL,
        supabase_secret_key=SECRET_KEY,
        **overrides,
    )


@pytest.fixture
async def db() -> AsyncIterator[Database]:
    database = Database(make_settings(database_url=DATABASE_URL))
    database.connect()
    yield database
    await database.disconnect()


@pytest.fixture
async def storage() -> AsyncIterator[StorageClient]:
    client = storage_from_settings(integration_settings())
    assert client is not None
    yield client
    await client.aclose()
