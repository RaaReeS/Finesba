"""Imágenes de las páginas de un documento para el visor de la revisión.

El navegador no recibe el PDF original para mostrarlo: recibe una imagen JPEG de
cada página, generada aquí. Así el visor funciona igual en todos los navegadores
(también en móvil, que no muestra PDF incrustados) y no hace falta pdf.js.
"""

import io
import threading
from collections import OrderedDict

import pymupdf
from PIL import Image, ImageOps

from app.pipeline.text import DocumentUnreadableError

# Ancho máximo en píxeles por nivel de zoom (1 = normal, 2 = ampliado).
WIDTHS = {1: 1100, 2: 2000}
ROTATIONS = (0, 90, 180, 270)  # grados, en el sentido de las agujas del reloj
JPEG_QUALITY = 82


def render_page(data: bytes, mime_type: str, page: int, zoom: int, rotation: int = 0) -> bytes:
    """JPEG de la página `page` (empieza en 1), girada `rotation` grados en sentido horario.

    Código síncrono: usar en un hilo.
    """
    if rotation not in ROTATIONS:
        raise ValueError(rotation)
    width = WIDTHS[zoom]
    if mime_type == "application/pdf":
        try:
            doc = pymupdf.open(stream=data, filetype="pdf")  # type: ignore[no-untyped-call]
        except Exception as exc:
            raise DocumentUnreadableError("unreadable", "El PDF no se puede leer.") from exc
        with doc:
            if not 1 <= page <= doc.page_count:
                raise IndexError(page)
            pdf_page = doc.load_page(page - 1)  # type: ignore[no-untyped-call]
            scale = min(width / pdf_page.rect.width, 4.0)
            matrix = pymupdf.Matrix(scale, scale)  # type: ignore[no-untyped-call]
            pix = pdf_page.get_pixmap(matrix=matrix, alpha=False)
            image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    else:
        if page != 1:
            raise IndexError(page)
        with Image.open(io.BytesIO(data)) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
        if image.width > width:
            image = image.resize(
                (width, round(image.height * width / image.width)), Image.Resampling.LANCZOS
            )
    if rotation:
        # PIL gira en sentido antihorario; `expand` recoloca el ancho y el alto.
        image = image.rotate(-rotation, expand=True)
        if image.width > width:
            image = image.resize(
                (width, round(image.height * width / image.width)), Image.Resampling.LANCZOS
            )
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=JPEG_QUALITY, optimize=True)
    return buffer.getvalue()


class PageCache:
    """Caché LRU en memoria de páginas ya generadas (por proceso)."""

    def __init__(self, max_items: int = 64) -> None:
        self._items: OrderedDict[tuple[str, int, int, int], bytes] = OrderedDict()
        self._max = max_items
        self._lock = threading.Lock()

    def get(self, key: tuple[str, int, int, int]) -> bytes | None:
        with self._lock:
            value = self._items.get(key)
            if value is not None:
                self._items.move_to_end(key)
            return value

    def put(self, key: tuple[str, int, int, int], value: bytes) -> None:
        with self._lock:
            self._items[key] = value
            self._items.move_to_end(key)
            while len(self._items) > self._max:
                self._items.popitem(last=False)
