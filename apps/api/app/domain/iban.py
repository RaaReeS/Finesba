"""IBAN: normalización y validación con el algoritmo ISO 13616 (módulo 97)."""

import re

_IBAN_RE = re.compile(r"^[A-Z]{2}\d{2}[A-Z0-9]{11,30}$")
_LENGTHS = {"ES": 24}


def normalize_iban(raw: str) -> str:
    return re.sub(r"[\s\-]", "", raw.upper())


def is_valid_iban(raw: str) -> bool:
    value = normalize_iban(raw)
    if not _IBAN_RE.match(value):
        return False
    expected = _LENGTHS.get(value[:2])
    if expected is not None and len(value) != expected:
        return False
    rearranged = value[4:] + value[:4]
    digits = "".join(str(int(ch, 36)) for ch in rearranged)
    return int(digits) % 97 == 1


def iban_check_digits(country: str, bban: str) -> str:
    """Dígitos de control para un BBAN (usado al generar datos de prueba)."""
    digits = "".join(str(int(ch, 36)) for ch in (bban + country + "00").upper())
    return f"{98 - int(digits) % 97:02d}"
