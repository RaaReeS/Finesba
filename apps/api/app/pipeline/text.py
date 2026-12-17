"""Obtención del texto de un documento: directo del PDF o mediante OCR.

- PDF con texto seleccionable: PyMuPDF extrae las palabras con sus coordenadas
  y se reconstruyen las líneas visuales (como las vería una persona), porque el
  orden interno de un PDF no siempre coincide con el orden de lectura.
- Página sin texto (escaneo) o imagen: se rasteriza y se aplica Tesseract.

El contenido del documento se trata siempre como datos: aquí solo se lee.
"""

import io
import logging
import shutil
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Literal, Protocol

import pymupdf
from PIL import Image, ImageOps

logger = logging.getLogger(__name__)

TextSource = Literal["pdf_text", "ocr", "mixed"]

# Menos caracteres que esto en una página de PDF = escaneo (o página en blanco).
MIN_PAGE_CHARS = 25
# Tolerancia vertical, en puntos, para considerar dos palabras de la misma línea.
LINE_TOLERANCE = 3.0
# Separación horizontal a partir de la cual se insertan dos espacios (columnas).
COLUMN_GAP = 18.0


class DocumentUnreadableError(Exception):
    """El documento no permite obtener texto (fallo permanente, no se reintenta)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class PageText:
    number: int  # empieza en 1
    lines: list[str]
    source: Literal["pdf_text", "ocr"]

    @property
    def text(self) -> str:
        return "\n".join(self.lines)


@dataclass
class DocumentText:
    pages: list[PageText] = field(default_factory=list)

    @property
    def source(self) -> TextSource:
        sources = {page.source for page in self.pages}
        if sources == {"pdf_text"}:
            return "pdf_text"
        if sources == {"ocr"}:
            return "ocr"
        return "mixed"

    @property
    def text(self) -> str:
        return "\n\n".join(f"--- Página {p.number} ---\n{p.text}" for p in self.pages)

    def numbered_lines(self) -> list[tuple[int, str]]:
        return [(p.number, line) for p in self.pages for line in p.lines if line.strip()]


class OcrEngine(Protocol):
    def recognize(self, image: Image.Image) -> list[str]: ...


class OcrUnavailableError(DocumentUnreadableError):
    def __init__(self) -> None:
        super().__init__(
            "ocr_unavailable",
            "El reconocimiento de texto (OCR) no está disponible en el servidor.",
        )


class TesseractOcr:
    """OCR local con Tesseract (gratuito; no envía nada a terceros)."""

    def __init__(self, language: str = "spa", timeout_seconds: int = 60) -> None:
        self.language = language
        self.timeout_seconds = timeout_seconds

    @staticmethod
    def available(language: str = "spa") -> bool:
        if shutil.which("tesseract") is None:
            return False
        import pytesseract  # type: ignore[import-untyped]

        try:
            return language in pytesseract.get_languages(config="")
        except Exception:
            return False

    def recognize(self, image: Image.Image) -> list[str]:
        import pytesseract

        if shutil.which("tesseract") is None:
            raise OcrUnavailableError()
        try:
            # psm 4: una columna de texto de tamaño variable; conserva mejor
            # las líneas "etiqueta ... importe" de las facturas que el modo 3.
            text: str = pytesseract.image_to_string(
                image, lang=self.language, config="--psm 4", timeout=self.timeout_seconds
            )
        except RuntimeError as exc:  # pytesseract lanza RuntimeError al agotar el tiempo
            raise DocumentUnreadableError(
                "ocr_timeout", "El reconocimiento de texto ha tardado demasiado."
            ) from exc
        return [line.strip() for line in text.splitlines() if line.strip()]


def _prepare_for_ocr(image: Image.Image) -> Image.Image:
    image = ImageOps.exif_transpose(image) or image  # fotos del móvil giradas
    image = image.convert("L")
    # Tesseract funciona mejor con el texto a ~300 ppp: se amplían imágenes pequeñas.
    if image.width < 1600:
        ratio = 1600 / image.width
        image = image.resize((1600, round(image.height * ratio)), Image.Resampling.LANCZOS)
    return ImageOps.autocontrast(image)


def _visual_lines(words: list[tuple[float, float, float, float, str]]) -> list[str]:
    """Agrupa palabras (x0, y0, x1, y1, texto) en líneas por su posición vertical."""
    rows: list[list[tuple[float, float, float, float, str]]] = []
    for word in sorted(words, key=lambda w: ((w[1] + w[3]) / 2, w[0])):
        center = (word[1] + word[3]) / 2
        if rows:
            last = rows[-1]
            last_center = sum((w[1] + w[3]) / 2 for w in last) / len(last)
            if abs(center - last_center) <= LINE_TOLERANCE:
                last.append(word)
                continue
        rows.append([word])
    lines: list[str] = []
    for row in rows:
        row.sort(key=lambda w: w[0])
        parts = [row[0][4]]
        for previous, current in pairwise(row):
            gap = current[0] - previous[2]
            parts.append(("  " if gap > COLUMN_GAP else " ") + current[4])
        lines.append("".join(parts))
    return lines


def extract_text(
    data: bytes, mime_type: str, ocr: OcrEngine, *, max_ocr_pages: int = 10, dpi: int = 300
) -> DocumentText:
    if mime_type == "application/pdf":
        return _pdf_text(data, ocr, max_ocr_pages=max_ocr_pages, dpi=dpi)
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.load()
            prepared = _prepare_for_ocr(image)
    except OSError as exc:
        raise DocumentUnreadableError("unreadable", "La imagen no se puede leer.") from exc
    lines = ocr.recognize(prepared)
    if not lines:
        raise DocumentUnreadableError("no_text", "No se ha encontrado texto legible en la imagen.")
    return DocumentText([PageText(1, lines, "ocr")])


def _pdf_text(data: bytes, ocr: OcrEngine, *, max_ocr_pages: int, dpi: int) -> DocumentText:
    pages: list[PageText] = []
    ocr_pages = 0
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")  # type: ignore[no-untyped-call]
    except Exception as exc:
        raise DocumentUnreadableError("unreadable", "El PDF no se puede leer.") from exc
    with doc:
        for index in range(doc.page_count):
            page = doc.load_page(index)  # type: ignore[no-untyped-call]
            words = [(w[0], w[1], w[2], w[3], w[4]) for w in page.get_text("words")]
            lines = _visual_lines(words)
            if sum(len(line) for line in lines) >= MIN_PAGE_CHARS:
                pages.append(PageText(index + 1, lines, "pdf_text"))
                continue
            if ocr_pages >= max_ocr_pages:
                logger.info("Límite de páginas con OCR alcanzado", extra={"page": index + 1})
                continue
            ocr_pages += 1
            pixmap = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
            image = Image.frombytes("L", (pixmap.width, pixmap.height), pixmap.samples)
            pages.append(PageText(index + 1, ocr.recognize(_prepare_for_ocr(image)), "ocr"))
    if not any(page.lines for page in pages):
        raise DocumentUnreadableError(
            "no_text", "No se ha encontrado texto legible en el documento."
        )
    return DocumentText(pages)
