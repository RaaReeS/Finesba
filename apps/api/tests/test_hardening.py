"""Endurecimiento (Fase 12): límite de peticiones y tamaño máximo de las peticiones."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.rate_limit import RateLimitedError, RateLimiter
from app.core.security import AuthUser
from app.main import create_app
from tests.conftest import make_settings


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_bucket_allows_the_limit_then_refills() -> None:
    clock = Clock()
    limiter = RateLimiter({"api": 60}, clock=clock)  # 1 ficha por segundo
    for _ in range(60):
        limiter.hit("api", "ana")
    with pytest.raises(RateLimitedError) as exc:
        limiter.hit("api", "ana")
    assert exc.value.retry_after == 1 and exc.value.headers == {"Retry-After": "1"}
    limiter.hit("api", "luis")  # cada usuario tiene su cubo
    clock.now += 1
    limiter.hit("api", "ana")  # se ha repuesto una ficha
    with pytest.raises(RateLimitedError):
        limiter.hit("api", "ana")


def test_categories_are_independent_and_can_be_disabled() -> None:
    limiter = RateLimiter({"export": 1}, clock=Clock())
    limiter.hit("export", "ana")
    with pytest.raises(RateLimitedError):
        limiter.hit("export", "ana")
    limiter.hit("api", "ana")
    off = RateLimiter({"export": 1}, enabled=False)
    for _ in range(5):
        off.hit("export", "ana")


def test_retry_after_reflects_the_refill_rate() -> None:
    limiter = RateLimiter({"assistant": 2}, clock=Clock())  # 1 ficha cada 30 s
    limiter.hit("assistant", "ana")
    limiter.hit("assistant", "ana")
    with pytest.raises(RateLimitedError) as exc:
        limiter.hit("assistant", "ana")
    assert exc.value.retry_after == 30


class FakeVerifier:
    async def verify(self, token: str) -> AuthUser:
        return AuthUser(id=token, email=None, claims={})


def client_with(**settings: object) -> TestClient:
    app = create_app(make_settings(**settings))
    app.state.token_verifier = FakeVerifier()
    return TestClient(app)


def test_api_returns_429_with_retry_after_per_user() -> None:
    with client_with(rate_limit_per_minute=10) as client:
        ana = {"Authorization": "Bearer ana"}
        statuses = [client.get("/v1/me", headers=ana).status_code for _ in range(11)]
        # Sin base de datos el endpoint responde 503, pero el límite va antes.
        assert statuses[:10] == [503] * 10 and statuses[10] == 429
        r = client.get("/v1/me", headers=ana)
        assert r.json()["error"]["code"] == "rate_limited"
        assert int(r.headers["Retry-After"]) >= 1
        assert "X-Request-ID" in r.headers
        assert client.get("/v1/me", headers={"Authorization": "Bearer luis"}).status_code == 503


def test_expensive_categories_have_their_own_limit() -> None:
    with client_with(rate_limit_exports_per_minute=2) as client:
        h = {"Authorization": "Bearer ana"}
        codes = [
            client.get("/v1/exports/invoices?format=csv", headers=h).status_code for _ in range(3)
        ]
        assert codes[2] == 429 and 429 not in codes[:2]
        assert client.get("/v1/me", headers=h).status_code == 503  # el resto sigue


def test_json_bodies_over_the_limit_are_rejected() -> None:
    with client_with(max_json_body_bytes=16 * 1024) as client:
        h = {"Authorization": "Bearer ana", "Content-Type": "application/json"}
        big = '{"question": "' + "a" * 20_000 + '"}'
        r = client.post("/v1/assistant/ask", headers=h, content=big)
        assert r.status_code == 413 and r.json()["error"]["code"] == "payload_too_large"
        assert r.headers["X-Content-Type-Options"] == "nosniff"

        # Sin Content-Length (por partes): se cuenta lo recibido.
        def chunks() -> Iterator[bytes]:
            for _ in range(5):
                yield b"a" * 5000

        r = client.post("/v1/assistant/ask", headers=h, content=chunks())
        assert r.status_code == 413
        # Lo pequeño pasa (aquí 503: no hay base de datos).
        small = client.post("/v1/assistant/ask", headers=h, json={"question": "gasto"})
        assert small.status_code == 503
