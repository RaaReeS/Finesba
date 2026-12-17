from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.core.errors import NotFoundError
from app.main import create_app
from tests.conftest import make_settings


class Payload(BaseModel):
    amount: int


def build_app() -> FastAPI:
    app = create_app(make_settings())

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("detalle interno que no debe filtrarse")

    @app.get("/missing")
    async def missing() -> None:
        raise NotFoundError("La factura no existe.")

    @app.post("/validate")
    async def validate(payload: Payload) -> Payload:
        return payload

    return app


def test_app_error_uses_standard_envelope() -> None:
    with TestClient(build_app()) as client:
        response = client.get("/missing")
    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "not_found"
    assert error["message"] == "La factura no existe."
    assert error["request_id"] == response.headers["X-Request-ID"]


def test_unhandled_error_hides_internals() -> None:
    with TestClient(build_app(), raise_server_exceptions=False) as client:
        response = client.get("/boom")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "detalle interno" not in response.text


def test_validation_error_does_not_echo_input() -> None:
    with TestClient(build_app()) as client:
        response = client.post("/validate", json={"amount": "dato-personal-12345678Z"})
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["details"][0]["field"] == "body.amount"
    assert "12345678Z" not in response.text


def test_unknown_route_returns_spanish_404(client: TestClient) -> None:
    response = client.get("/no-existe")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
