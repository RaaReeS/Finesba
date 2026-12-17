"""Validación de los documentos subidos.

El tipo real del archivo se determina por su contenido (firma o *magic bytes*),
no por la extensión ni por el Content-Type que envía el navegador: ambos los
controla el cliente. Después se abre el archivo con un lector específico para
detectar archivos corruptos, PDF cifrados o imágenes desproporcionadas.

Nada de lo que contiene el archivo se ejecuta ni se interpreta como órdenes:
solo se leen su estructura y su número de páginas.
"""

import hashlib
import io
import os
import re
import unicodedata
import warnings
from dataclasses import dataclass
from typing import Literal

import pymupdf
from PIL import Image, UnidentifiedImageError

from app.core.errors import AppError

MimeType = Literal["application/pdf", "image/jpeg", "image/png"]

_SIGNATURES: tuple[tuple[bytes, MimeType], ...] = (
    (b"%PDF-", "application/pdf"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
)
EXTENSIONS: dict[MimeType, tuple[str, ...]] = {
    "application/pdf": (".pdf",),
    "image/jpeg": (".jpg", ".jpeg"),
    "image/png": (".png",),
}
_PIL_FORMATS: dict[MimeType, str] = {"image/jpeg": "JPEG", "image/png": "PNG"}
# La especificación PDF permite basura antes de la cabecera; se tolera 1 KiB.
_PDF_HEADER_WINDOW = 1024


class InvalidFileError(AppError):
    status_code = 422
    code = "invalid_file"
    message = "El archivo no es válido."


class FileTooLargeError(InvalidFileError):
    status_code = 413
    code = "file_too_large"


@dataclass(frozen=True)
class FileLimits:
    max_bytes: int
    max_pdf_pages: int
    max_image_pixels: int


@dataclass(frozen=True)
class FileInfo:
    mime_type: MimeType
    extension: str
    size_bytes: int
    sha256: str
    page_count: int


def clean_filename(raw: str) -> str:
    """Nombre para mostrar: sin rutas, sin caracteres de control y de longitud acotada.

    Nunca se usa para construir rutas de Storage: allí solo hay UUID generados.
    """
    name = unicodedata.normalize("NFC", raw)
    name = re.split(r"[\\/]", name)[-1]
    name = "".join(ch for ch in name if unicodedata.category(ch)[0] != "C").strip(" .")
    if not name:
        raise InvalidFileError("El archivo debe tener nombre.", details=[{"field": "filename"}])
    if len(name) > 255:
        stem, ext = os.path.splitext(name)
        name = stem[: 255 - len(ext)] + ext
    return name


def detect_mime(data: bytes) -> MimeType | None:
    for signature, mime in _SIGNATURES:
        if data.startswith(signature):
            return mime
    if b"%PDF-" in data[:_PDF_HEADER_WINDOW]:
        return "application/pdf"
    return None


def inspect_file(data: bytes, filename: str, limits: FileLimits) -> FileInfo:
    """Valida el archivo y devuelve sus metadatos, o lanza InvalidFileError."""
    size = len(data)
    if size == 0:
        raise InvalidFileError("El archivo está vacío.")
    if size > limits.max_bytes:
        raise FileTooLargeError(
            f"El archivo supera el tamaño máximo de {limits.max_bytes // (1024 * 1024)} MB."
        )

    mime = detect_mime(data)
    if mime is None:
        raise InvalidFileError(
            "Formato no admitido. Sube facturas en PDF, JPG o PNG.",
        )
    extension = os.path.splitext(filename)[1].lower()
    if extension not in EXTENSIONS[mime]:
        # Un .pdf que en realidad es una imagen (o al revés) suele indicar un
        # archivo renombrado o manipulado: se rechaza en lugar de adivinar.
        raise InvalidFileError(
            "El contenido del archivo no corresponde a su extensión.",
            details=[{"field": "filename", "type": "extension_mismatch"}],
        )

    if mime == "application/pdf":
        pages = _inspect_pdf(data, limits)
    else:
        pages = _inspect_image(data, mime, limits)

    return FileInfo(
        mime_type=mime,
        extension=EXTENSIONS[mime][0],
        size_bytes=size,
        sha256=hashlib.sha256(data).hexdigest(),
        page_count=pages,
    )


def _inspect_pdf(data: bytes, limits: FileLimits) -> int:
    try:
        with pymupdf.open(stream=data, filetype="pdf") as doc:  # type: ignore[no-untyped-call]
            if doc.needs_pass:
                raise InvalidFileError(
                    "El PDF está protegido con contraseña. Quita la protección y vuelve a subirlo."
                )
            pages = int(doc.page_count)
            if pages > 0:
                doc.load_page(0)  # fuerza a leer el árbol de páginas
    except InvalidFileError:
        raise
    except Exception as exc:  # PyMuPDF lanza varios tipos según el daño del archivo
        raise InvalidFileError("El PDF está dañado o no se puede leer.") from exc
    if pages == 0:
        raise InvalidFileError("El PDF no tiene páginas.")
    if pages > limits.max_pdf_pages:
        raise InvalidFileError(
            f"El PDF tiene {pages} páginas; el máximo es {limits.max_pdf_pages}."
        )
    return pages


def _inspect_image(data: bytes, mime: MimeType, limits: FileLimits) -> int:
    try:
        with warnings.catch_warnings():
            # Pillow avisa (no falla) con imágenes enormes; aquí se trata como error.
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as img:
                if img.format != _PIL_FORMATS[mime]:
                    raise InvalidFileError("La imagen no tiene un formato válido.")
                width, height = img.size
                # Se comprueba antes de decodificar: protege frente a "bombas de
                # descompresión" (archivos pequeños que ocupan gigas en memoria).
                if width * height > limits.max_image_pixels:
                    raise InvalidFileError(
                        "La imagen tiene una resolución demasiado alta. "
                        "Redúcela e inténtalo de nuevo."
                    )
                img.verify()  # comprueba la integridad sin decodificar toda la imagen
    except InvalidFileError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise InvalidFileError("La imagen está dañada o no se puede leer.") from None
    except Exception as exc:
        raise InvalidFileError("La imagen está dañada o no se puede leer.") from exc
    return 1
