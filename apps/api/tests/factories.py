"""Generadores de archivos de prueba (se crean en memoria, sin datos reales)."""

import io
from typing import Any

import pymupdf
from PIL import Image


def make_pdf(pages: int = 1, text: str = "FACTURA 2026-0001", password: str | None = None) -> bytes:
    doc = pymupdf.open()  # type: ignore[no-untyped-call]
    for number in range(pages):
        page = doc.new_page()
        page.insert_text((72, 72), f"{text} · página {number + 1}")
    options: dict[str, Any] = {}
    if password:
        options = {
            "encryption": pymupdf.PDF_ENCRYPT_AES_256,
            "user_pw": password,
            "owner_pw": password,
        }
    data: bytes = doc.tobytes(**options)  # type: ignore[no-untyped-call]
    doc.close()  # type: ignore[no-untyped-call]
    return data


def make_image(fmt: str = "PNG", size: tuple[int, int] = (64, 32)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, "white").save(buffer, format=fmt)
    return buffer.getvalue()
