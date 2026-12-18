"""Worker de procesamiento: `python -m app.worker`.

Consume la cola `processing_jobs` de PostgreSQL. Se pueden arrancar varios a la
vez (cada trabajo lo reserva uno solo gracias a `FOR UPDATE SKIP LOCKED`).

Se detiene limpiamente con SIGINT/SIGTERM: termina el trabajo en curso y sale.
Si muere de golpe, el trabajo queda "running" y otro worker lo recupera cuando
supera `WORKER_STALE_AFTER_SECONDS`.
"""

import asyncio
import contextlib
import logging
import os
import signal
import socket

import httpx2 as httpx

from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.db.session import Database
from app.demo.service import purge_expired_demos
from app.extraction.llm.clients import LlmClient, ProviderId
from app.extraction.llm.providers import build_client, catalog
from app.pipeline.text import TesseractOcr
from app.services.processing import Processor
from app.storage.client import storage_from_settings

logger = logging.getLogger("app.worker")
REAP_EVERY_SECONDS = 60


async def run(settings: Settings, stop: asyncio.Event) -> None:
    storage = storage_from_settings(settings)
    if storage is None:
        raise SystemExit("Falta configurar SUPABASE_URL y SUPABASE_SECRET_KEY para el worker.")
    db = Database(settings)
    if not db.configured:
        raise SystemExit("Falta configurar DATABASE_URL para el worker.")
    db.connect()
    ocr = TesseractOcr(language=settings.ocr_language, timeout_seconds=settings.ocr_timeout_seconds)
    if not TesseractOcr.available():
        logger.warning("Tesseract no está instalado: los escaneos fallarán con 'ocr_unavailable'")
    worker_id = f"{socket.gethostname()}:{os.getpid()}"
    # Un cliente HTTP compartido para los proveedores de IA (conexiones reutilizadas).
    http = httpx.AsyncClient(follow_redirects=False)

    def llm(provider: ProviderId) -> LlmClient:
        return build_client(provider, settings, http)

    processor = Processor(db, storage, settings, ocr, worker_id, llm=llm)
    providers = [p.id for p in catalog(settings).values() if p.configured]
    logger.info("Worker iniciado", extra={"worker": worker_id, "ai_providers": providers})
    loop = asyncio.get_running_loop()
    last_reap = 0.0
    try:
        while not stop.is_set():
            try:
                if loop.time() - last_reap >= REAP_EVERY_SECONDS:
                    await processor.reap_stale()
                    # Cuentas demo caducadas: datos, archivos y usuario (Fase 13).
                    await purge_expired_demos(db, storage)
                    last_reap = loop.time()
                if await processor.run_once():
                    continue  # puede haber más trabajos: sin esperar
            except Exception:
                # Base de datos o Storage caídos: se registra y se reintenta tras la espera.
                logger.exception("Error en el bucle del worker")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=settings.worker_poll_seconds)
    finally:
        await http.aclose()
        await storage.aclose()
        await db.disconnect()
        logger.info("Worker detenido")


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    stop = asyncio.Event()

    async def runner() -> None:
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            with contextlib.suppress(NotImplementedError):  # Windows no admite señales en el bucle
                loop.add_signal_handler(sig, stop.set)
        await run(settings, stop)

    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(runner())


if __name__ == "__main__":
    main()
