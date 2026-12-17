"""Validación de archivos subidos: tipo real, integridad y límites."""

import hashlib

import pytest

from app.domain.files import (
    FileLimits,
    FileTooLargeError,
    InvalidFileError,
    clean_filename,
    detect_mime,
    inspect_file,
)
from tests.factories import make_image, make_pdf

LIMITS = FileLimits(max_bytes=5 * 1024 * 1024, max_pdf_pages=5, max_image_pixels=4_000_000)


def test_valid_pdf_reports_pages_and_hash() -> None:
    data = make_pdf(pages=3)
    info = inspect_file(data, "factura.PDF", LIMITS)
    assert info.mime_type == "application/pdf"
    assert info.extension == ".pdf"
    assert info.page_count == 3
    assert info.size_bytes == len(data)
    assert info.sha256 == hashlib.sha256(data).hexdigest()


@pytest.mark.parametrize(
    ("fmt", "name", "mime"),
    [
        ("PNG", "ticket.png", "image/png"),
        ("JPEG", "foto.jpeg", "image/jpeg"),
        ("JPEG", "f.JPG", "image/jpeg"),
    ],
)
def test_valid_images(fmt: str, name: str, mime: str) -> None:
    info = inspect_file(make_image(fmt), name, LIMITS)
    assert info.mime_type == mime
    assert info.page_count == 1


def test_empty_file_rejected() -> None:
    with pytest.raises(InvalidFileError, match="vacío"):
        inspect_file(b"", "factura.pdf", LIMITS)


def test_too_large_rejected_with_413() -> None:
    limits = FileLimits(max_bytes=1024, max_pdf_pages=5, max_image_pixels=4_000_000)
    with pytest.raises(FileTooLargeError) as exc:
        inspect_file(b"%PDF-" + b"0" * 2000, "factura.pdf", limits)
    assert exc.value.status_code == 413


def test_text_file_renamed_as_pdf_rejected() -> None:
    with pytest.raises(InvalidFileError, match="Formato no admitido"):
        inspect_file(b"Esto no es un PDF", "factura.pdf", LIMITS)


def test_executable_disguised_as_image_rejected() -> None:
    with pytest.raises(InvalidFileError, match="Formato no admitido"):
        inspect_file(b"MZ\x90\x00" + b"\x00" * 100, "foto.png", LIMITS)


def test_extension_must_match_content() -> None:
    with pytest.raises(InvalidFileError, match="no corresponde a su extensión"):
        inspect_file(make_image("PNG"), "factura.pdf", LIMITS)
    with pytest.raises(InvalidFileError, match="no corresponde a su extensión"):
        inspect_file(make_pdf(), "factura.png", LIMITS)


def test_corrupt_pdf_rejected() -> None:
    with pytest.raises(InvalidFileError, match="dañado"):
        inspect_file(b"%PDF-1.7\n" + b"\x00garbage" * 50, "factura.pdf", LIMITS)


def test_encrypted_pdf_rejected() -> None:
    with pytest.raises(InvalidFileError, match="contraseña"):
        inspect_file(make_pdf(password="secreta"), "factura.pdf", LIMITS)


def test_too_many_pages_rejected() -> None:
    with pytest.raises(InvalidFileError, match="6 páginas"):
        inspect_file(make_pdf(pages=6), "factura.pdf", LIMITS)


def test_truncated_png_rejected() -> None:
    data = make_image("PNG")
    with pytest.raises(InvalidFileError, match="dañada"):
        inspect_file(data[: len(data) // 2], "ticket.png", LIMITS)


def test_oversized_image_rejected_before_decoding() -> None:
    # 3000 × 2000 = 6 MP > 4 MP permitidos: se rechaza leyendo solo la cabecera.
    with pytest.raises(InvalidFileError, match="resolución"):
        inspect_file(make_image("PNG", (3000, 2000)), "foto.png", LIMITS)


def test_detect_mime_tolerates_leading_bytes_in_pdf() -> None:
    assert detect_mime(b"\r\n%PDF-1.4 ...") == "application/pdf"
    assert detect_mime(b"GIF89a") is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("C:\\fakepath\\factura.pdf", "factura.pdf"),
        ("../../etc/passwd.pdf", "passwd.pdf"),
        ("fac\x00tu\nra.pdf", "factura.pdf"),
        ("  Factura enero.pdf  ", "Factura enero.pdf"),
        ("Cafe\u0301.pdf", "Café.pdf"),  # normalizado a NFC
    ],
)
def test_clean_filename(raw: str, expected: str) -> None:
    assert clean_filename(raw) == expected


def test_clean_filename_truncates_keeping_extension() -> None:
    name = clean_filename("a" * 400 + ".pdf")
    assert len(name) == 255
    assert name.endswith(".pdf")


def test_clean_filename_rejects_empty() -> None:
    with pytest.raises(InvalidFileError):
        clean_filename(" ../ ")
