"""Verificación de los tokens de acceso emitidos por Supabase Auth.

Supabase firma los JWT con una clave asimétrica (ES256/RS256) y publica las
claves públicas en un endpoint JWKS. La API descarga esas claves, las cachea y
verifica cada token localmente: firma, caducidad, emisor, audiencia y rol.

Por qué así:
  * Sin secretos compartidos: con la clave pública solo se puede verificar, no firmar.
  * Sin llamada de red por petición: la verificación es local y rápida.
  * Rotación de claves: si llega un token con un `kid` desconocido se recargan
    las claves (como mucho una vez cada MIN_REFRESH_SECONDS, para que un
    atacante no pueda forzar descargas continuas).
"""

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Any

import httpx2 as httpx
import jwt
from jwt import PyJWK

from app.core.errors import AppError, UnauthorizedError

logger = logging.getLogger(__name__)

ALLOWED_ALGORITHMS = ["ES256", "RS256"]
MIN_REFRESH_SECONDS = 30


class AuthNotConfiguredError(AppError):
    status_code = 503
    code = "auth_not_configured"
    message = "La autenticación no está configurada en el servidor."


class InvalidTokenError(UnauthorizedError):
    code = "invalid_token"
    message = "La sesión no es válida o ha caducado. Vuelve a iniciar sesión."


@dataclass(frozen=True, slots=True)
class AuthUser:
    """Usuario autenticado extraído de un token verificado."""

    id: str
    email: str | None
    claims: dict[str, Any]


class JwksCache:
    def __init__(self, url: str, ttl_seconds: int, timeout: float = 5.0) -> None:
        self._url = url
        self._ttl = ttl_seconds
        self._timeout = timeout
        self._keys: dict[str, PyJWK] = {}
        self._fetched_at = 0.0
        self._lock = asyncio.Lock()

    def _expired(self) -> bool:
        return time.monotonic() - self._fetched_at > self._ttl

    async def _refresh(self) -> None:
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.get(self._url)
            response.raise_for_status()
            payload = response.json()
        keys: dict[str, PyJWK] = {}
        for jwk in payload.get("keys", []):
            if jwk.get("alg") in ALLOWED_ALGORITHMS and jwk.get("kid"):
                keys[jwk["kid"]] = PyJWK.from_dict(jwk)
        self._keys = keys
        self._fetched_at = time.monotonic()

    async def get_key(self, kid: str) -> PyJWK | None:
        if kid in self._keys and not self._expired():
            return self._keys[kid]
        async with self._lock:
            recently_fetched = time.monotonic() - self._fetched_at < MIN_REFRESH_SECONDS
            if kid in self._keys and not self._expired():
                return self._keys[kid]
            if not recently_fetched or self._expired():
                try:
                    await self._refresh()
                except (httpx.HTTPError, ValueError) as exc:
                    logger.warning(
                        "No se pudieron descargar las claves JWKS",
                        extra={
                            "error": type(exc).__name__,
                        },
                    )
                    # Si había claves válidas, se siguen usando hasta poder renovarlas.
            return self._keys.get(kid)


class TokenVerifier:
    def __init__(self, jwks: JwksCache, issuer: str, audience: str) -> None:
        self._jwks = jwks
        self._issuer = issuer
        self._audience = audience

    async def verify(self, token: str) -> AuthUser:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as exc:
            raise InvalidTokenError() from exc

        # Rechaza "none", HS256 y cualquier algoritmo no previsto antes de buscar la clave.
        if header.get("alg") not in ALLOWED_ALGORITHMS or not header.get("kid"):
            raise InvalidTokenError()

        key = await self._jwks.get_key(header["kid"])
        if key is None:
            raise InvalidTokenError()

        try:
            claims: dict[str, Any] = jwt.decode(
                token,
                key=key,
                algorithms=ALLOWED_ALGORITHMS,
                audience=self._audience,
                issuer=self._issuer,
                options={"require": ["exp", "iat", "sub", "aud", "iss"]},
                leeway=10,
            )
        except jwt.PyJWTError as exc:
            raise InvalidTokenError() from exc

        # Solo usuarios con sesión iniciada (no la clave anónima ni service_role).
        if claims.get("role") != "authenticated":
            raise InvalidTokenError()

        return AuthUser(id=str(claims["sub"]), email=claims.get("email"), claims=claims)
