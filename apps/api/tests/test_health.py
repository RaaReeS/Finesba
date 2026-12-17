from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import make_settings


def test_live_returns_ok(client: TestClient) -> None:
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_without_database_reports_disabled(client: TestClient) -> None:
    response = client.get("/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["environment"] == "test"
    assert body["checks"]["PostgreSQL"]["status"] == "disabled"
    assert body["checks"]["Almacenamiento"]["status"] == "disabled"


def test_ready_with_unreachable_database_is_degraded() -> None:
    # Puerto 1 en localhost: conexión rechazada de inmediato.
    settings = make_settings(
        database_url="postgresql://user:secret@127.0.0.1:1/db", database_timeout_seconds=1
    )
    with TestClient(create_app(settings)) as client:
        response = client.get("/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["checks"]["PostgreSQL"]["status"] == "error"
    # Nunca se filtran credenciales ni detalles internos.
    assert "secret" not in response.text
