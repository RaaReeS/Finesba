"""Gestión centralizada de errores.

Todas las respuestas de error comparten el mismo formato:

    {"error": {"code": "...", "message": "...", "request_id": "...", "details": [...]}}

- `code` es estable y apto para que el frontend decida qué mostrar.
- `message` está en español y es apto para el usuario final.
- Los errores inesperados nunca exponen trazas ni detalles internos.
"""

import logging
from typing import Any, cast

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.context import get_request_id

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Error de dominio controlado. Las subclases fijan el código y el estado HTTP."""

    status_code: int = status.HTTP_400_BAD_REQUEST
    code: str = "bad_request"
    message: str = "La petición no es válida."
    # Cabeceras extra de la respuesta (p. ej. Retry-After en un 429).
    headers: dict[str, str] | None = None

    def __init__(self, message: str | None = None, *, details: list[dict[str, Any]] | None = None):
        self.message = message or self.message
        self.details = details
        super().__init__(self.message)


class NotFoundError(AppError):
    status_code = status.HTTP_404_NOT_FOUND
    code = "not_found"
    message = "El recurso solicitado no existe."


class UnauthorizedError(AppError):
    status_code = status.HTTP_401_UNAUTHORIZED
    code = "unauthorized"
    message = "Debes iniciar sesión para continuar."


class ForbiddenError(AppError):
    status_code = status.HTTP_403_FORBIDDEN
    code = "forbidden"
    message = "No tienes permiso para realizar esta acción."


class ConflictError(AppError):
    status_code = status.HTTP_409_CONFLICT
    code = "conflict"
    message = "La operación entra en conflicto con el estado actual."


class RateLimitedError(AppError):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    code = "rate_limited"
    message = "Has realizado demasiadas peticiones. Inténtalo de nuevo en unos minutos."


_HTTP_CODES: dict[int, tuple[str, str]] = {
    400: ("bad_request", "La petición no es válida."),
    401: ("unauthorized", "Debes iniciar sesión para continuar."),
    403: ("forbidden", "No tienes permiso para realizar esta acción."),
    404: ("not_found", "El recurso solicitado no existe."),
    405: ("method_not_allowed", "Método no permitido."),
    413: ("payload_too_large", "El archivo o la petición es demasiado grande."),
    429: ("rate_limited", "Has realizado demasiadas peticiones."),
}


def error_body(
    code: str, message: str, details: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    body: dict[str, Any] = {"code": code, "message": message, "request_id": get_request_id()}
    if details:
        body["details"] = details
    return {"error": body}


async def _app_error_handler(_: Request, exc: Exception) -> JSONResponse:
    exc = cast(AppError, exc)  # Starlette solo invoca este handler para AppError
    return JSONResponse(
        status_code=exc.status_code,
        content=error_body(exc.code, exc.message, exc.details),
        headers=exc.headers,
    )


def _validation_detail(err: Any) -> dict[str, Any]:
    detail: dict[str, Any] = {
        "field": ".".join(str(p) for p in err.get("loc", ())),
        "type": err.get("type"),
    }
    # Los mensajes de nuestros validadores son textos fijos en español (sin el valor).
    if err.get("type") == "value_error":
        detail["message"] = str(err.get("ctx", {}).get("error", ""))
    return detail


async def _validation_handler(_: Request, exc: Exception) -> JSONResponse:
    exc = cast(RequestValidationError, exc)
    # Solo devolvemos ubicación y tipo de error: nunca el valor recibido,
    # que podría contener datos personales.
    details = [_validation_detail(err) for err in exc.errors()]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content=error_body("validation_error", "Algunos datos no son válidos.", details),
    )


async def _http_exception_handler(_: Request, exc: Exception) -> JSONResponse:
    exc = cast(StarletteHTTPException, exc)
    code, message = _HTTP_CODES.get(exc.status_code, ("http_error", "Error en la petición."))
    return JSONResponse(
        status_code=exc.status_code,
        content=error_body(code, message),
        headers=getattr(exc, "headers", None),
    )


async def _unhandled_handler(_: Request, exc: Exception) -> JSONResponse:
    logger.exception("Error no controlado", exc_info=exc)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=error_body("internal_error", "Se ha producido un error inesperado."),
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _app_error_handler)
    app.add_exception_handler(RequestValidationError, _validation_handler)
    app.add_exception_handler(StarletteHTTPException, _http_exception_handler)
    app.add_exception_handler(Exception, _unhandled_handler)
