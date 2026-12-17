"""Tests unitarios de la verificación de tokens (sin red: claves generadas en el test)."""

import time
from collections.abc import Iterator
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from jwt import PyJWK

from app.core.security import InvalidTokenError, JwksCache, TokenVerifier
from app.main import create_app
from tests.conftest import make_settings

ISSUER = "http://supabase.test/auth/v1"
KID = "test-key"


class StaticJwks(JwksCache):
    def __init__(self, keys: dict[str, PyJWK]) -> None:
        super().__init__("http://unused", ttl_seconds=600)
        self._static = keys

    async def get_key(self, kid: str) -> PyJWK | None:
        return self._static.get(kid)


@pytest.fixture(scope="module")
def private_key() -> ec.EllipticCurvePrivateKey:
    return ec.generate_private_key(ec.SECP256R1())


@pytest.fixture
def verifier(private_key: ec.EllipticCurvePrivateKey) -> TokenVerifier:
    public_jwk = jwt.algorithms.ECAlgorithm.to_jwk(private_key.public_key(), as_dict=True)
    public_jwk.update({"kid": KID, "alg": "ES256"})
    return TokenVerifier(
        StaticJwks({KID: PyJWK.from_dict(public_jwk)}), issuer=ISSUER, audience="authenticated"
    )


def make_token(key: Any, *, alg: str = "ES256", kid: str = KID, **overrides: Any) -> str:
    now = int(time.time())
    claims: dict[str, Any] = {
        "sub": "8b0e7c55-6f53-4d1a-9a55-0b4c3c6f1a11",
        "email": "ana@example.com",
        "role": "authenticated",
        "aud": "authenticated",
        "iss": ISSUER,
        "iat": now,
        "exp": now + 3600,
    }
    claims.update(overrides)
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, key, algorithm=alg, headers={"kid": kid})


async def test_valid_token_returns_user(verifier: TokenVerifier, private_key: Any) -> None:
    user = await verifier.verify(make_token(private_key))
    assert user.id == "8b0e7c55-6f53-4d1a-9a55-0b4c3c6f1a11"
    assert user.email == "ana@example.com"


@pytest.mark.parametrize(
    "overrides",
    [
        {"exp": int(time.time()) - 60},  # caducado
        {"aud": "otra-app"},  # audiencia incorrecta
        {"iss": "https://atacante.test/auth/v1"},  # emisor incorrecto
        {"role": "anon"},  # clave anónima, no un usuario
        {"role": "service_role"},  # nunca se acepta un token de servicio
        {"sub": None},  # falta el sujeto
    ],
    ids=["expired", "audience", "issuer", "anon", "service_role", "no_sub"],
)
async def test_rejects_invalid_claims(
    verifier: TokenVerifier, private_key: Any, overrides: dict[str, Any]
) -> None:
    with pytest.raises(InvalidTokenError):
        await verifier.verify(make_token(private_key, **overrides))


async def test_rejects_token_signed_with_other_key(verifier: TokenVerifier) -> None:
    attacker_key = ec.generate_private_key(ec.SECP256R1())
    with pytest.raises(InvalidTokenError):
        await verifier.verify(make_token(attacker_key))


async def test_rejects_symmetric_algorithm(verifier: TokenVerifier) -> None:
    # Ataque clásico de confusión de algoritmos: HS256 firmado con un secreto cualquiera.
    token = make_token("secreto-cualquiera-de-al-menos-32-bytes!!", alg="HS256")
    with pytest.raises(InvalidTokenError):
        await verifier.verify(token)


async def test_rejects_unsigned_token(verifier: TokenVerifier) -> None:
    token = make_token(None, alg="none")
    with pytest.raises(InvalidTokenError):
        await verifier.verify(token)


async def test_rejects_unknown_kid(verifier: TokenVerifier, private_key: Any) -> None:
    with pytest.raises(InvalidTokenError):
        await verifier.verify(make_token(private_key, kid="desconocida"))


async def test_rejects_garbage(verifier: TokenVerifier) -> None:
    with pytest.raises(InvalidTokenError):
        await verifier.verify("esto.no.es-un-jwt")


async def test_jwks_refresh_is_throttled(monkeypatch: pytest.MonkeyPatch) -> None:
    cache = JwksCache("http://unused", ttl_seconds=600)
    calls = 0

    async def fake_refresh() -> None:
        nonlocal calls
        calls += 1
        cache._fetched_at = time.monotonic()

    monkeypatch.setattr(cache, "_refresh", fake_refresh)
    for _ in range(5):
        assert await cache.get_key("kid-inexistente") is None
    # Un atacante que envía kids aleatorios no provoca una descarga por petición.
    assert calls == 1


@pytest.fixture
def auth_client() -> Iterator[TestClient]:
    settings = make_settings(supabase_url="http://supabase.test")
    with TestClient(create_app(settings)) as client:
        yield client


def test_protected_endpoint_requires_token(auth_client: TestClient) -> None:
    response = auth_client.get("/v1/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_token"


def test_protected_endpoint_without_auth_config(client: TestClient) -> None:
    response = client.get("/v1/me", headers={"Authorization": "Bearer x"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "auth_not_configured"
