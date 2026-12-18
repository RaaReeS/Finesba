"""Límite de peticiones por usuario (cubo de fichas en memoria).

Cada usuario tiene un cubo por categoría: «api» para cualquier petición
autenticada y cubos más pequeños para lo costoso (subir, exportar, preguntar al
asistente). Las fichas se reponen de forma continua; al vaciarse, 429 con
`Retry-After`.

Limitación conocida: el estado vive en la memoria de cada proceso. Con varias
réplicas del API, cada una cuenta por su lado (el límite efectivo se multiplica);
para eso haría falta un almacén compartido (Redis). Para una instancia es exacto.
"""

import math
import time
from collections.abc import Callable
from dataclasses import dataclass

from app.core.errors import AppError

# Peticiones por minuto de cada categoría.
DEFAULT_LIMITS: dict[str, int] = {
    "api": 600,
    "upload": 60,
    "export": 20,
    "assistant": 30,
}
MAX_KEYS = 50_000  # tope de memoria: se purgan los cubos llenos (inactivos)


class RateLimitedError(AppError):
    status_code = 429
    code = "rate_limited"
    message = "Demasiadas peticiones seguidas. Espera unos segundos y vuelve a intentarlo."

    def __init__(self, retry_after: int) -> None:
        super().__init__()
        self.retry_after = retry_after
        self.headers = {"Retry-After": str(retry_after)}


@dataclass
class _Bucket:
    tokens: float
    updated: float


class RateLimiter:
    def __init__(
        self,
        limits: dict[str, int] | None = None,
        *,
        enabled: bool = True,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.limits = {**DEFAULT_LIMITS, **(limits or {})}
        self.enabled = enabled
        self.clock = clock
        self._buckets: dict[tuple[str, str], _Bucket] = {}

    def hit(self, category: str, key: str) -> None:
        """Consume una ficha o lanza `RateLimitedError`."""
        if not self.enabled:
            return
        capacity = self.limits[category]
        rate = capacity / 60  # fichas por segundo
        now = self.clock()
        bucket = self._buckets.get((category, key))
        if bucket is None:
            if len(self._buckets) >= MAX_KEYS:
                self._purge(now)
            bucket = self._buckets[(category, key)] = _Bucket(capacity, now)
        else:
            bucket.tokens = min(capacity, bucket.tokens + (now - bucket.updated) * rate)
            bucket.updated = now
        if bucket.tokens < 1:
            raise RateLimitedError(max(1, math.ceil((1 - bucket.tokens) / rate)))
        bucket.tokens -= 1

    def _purge(self, now: float) -> None:
        for k, b in list(self._buckets.items()):
            capacity = self.limits[k[0]]
            if b.tokens + (now - b.updated) * capacity / 60 >= capacity:
                del self._buckets[k]
