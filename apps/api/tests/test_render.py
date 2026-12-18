"""Imágenes de página para el visor de la revisión."""

import io

import pytest
from PIL import Image

from app.pipeline.render import WIDTHS, PageCache, render_page
from app.pipeline.text import DocumentUnreadableError
from tests.factories import make_image, make_pdf


def _size(jpeg: bytes) -> tuple[int, int]:
    with Image.open(io.BytesIO(jpeg)) as image:
        assert image.format == "JPEG"
        return image.size


def test_renders_each_pdf_page_at_the_requested_width() -> None:
    pdf = make_pdf(pages=2)
    assert _size(render_page(pdf, "application/pdf", 1, 1))[0] == WIDTHS[1]
    assert _size(render_page(pdf, "application/pdf", 2, 2))[0] == WIDTHS[2]


def test_rejects_pages_out_of_range() -> None:
    pdf = make_pdf(pages=1)
    with pytest.raises(IndexError):
        render_page(pdf, "application/pdf", 2, 1)
    with pytest.raises(IndexError):
        render_page(make_image(), "image/png", 2, 1)


def test_images_are_never_enlarged_but_large_ones_shrink() -> None:
    assert _size(render_page(make_image(size=(64, 32)), "image/png", 1, 1)) == (64, 32)
    wide = make_image(fmt="JPEG", size=(3000, 1500))
    assert _size(render_page(wide, "image/jpeg", 1, 1)) == (WIDTHS[1], 550)


def test_rotation_swaps_width_and_height_and_keeps_the_width_limit() -> None:
    image = make_image(size=(64, 32))
    assert _size(render_page(image, "image/png", 1, 1, rotation=90)) == (32, 64)
    assert _size(render_page(image, "image/png", 1, 1, rotation=180)) == (64, 32)
    # Una página A4 girada no supera el ancho del nivel de zoom.
    width, height = _size(render_page(make_pdf(pages=1), "application/pdf", 1, 1, rotation=270))
    assert width == WIDTHS[1] and width > height
    with pytest.raises(ValueError):
        render_page(image, "image/png", 1, 1, rotation=45)


def test_unreadable_pdf() -> None:
    with pytest.raises(DocumentUnreadableError):
        render_page(b"%PDF-1.7 roto", "application/pdf", 1, 1)


def test_page_cache_evicts_the_least_recently_used() -> None:
    cache = PageCache(max_items=2)
    cache.put(("a", 1, 1, 0), b"a")
    cache.put(("b", 1, 1, 0), b"b")
    assert cache.get(("a", 1, 1, 0)) == b"a"  # «a» pasa a ser la más reciente
    cache.put(("c", 1, 1, 0), b"c")
    assert cache.get(("b", 1, 1, 0)) is None
    assert cache.get(("a", 1, 1, 0)) == b"a"
    assert cache.get(("c", 1, 1, 0)) == b"c"
