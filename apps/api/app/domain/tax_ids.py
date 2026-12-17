"""Identificadores fiscales españoles: NIF (DNI), NIE y CIF/NIF de entidades.

La validación comprueba el formato y el carácter de control oficial. Un
identificador válido no prueba que exista ni a quién pertenece.
"""

import re
from typing import Literal

TaxIdKind = Literal["nif", "nie", "cif"]

_DNI_LETTERS = "TRWAGMYFPDXBNJZSQVHLCKE"
_CIF_CONTROL_LETTERS = "JABCDEFGHI"
_NIF_RE = re.compile(r"^\d{8}[A-Z]$")
_NIE_RE = re.compile(r"^[XYZ]\d{7}[A-Z]$")
_CIF_RE = re.compile(r"^[ABCDEFGHJNPQRSUVW]\d{7}[0-9A-J]$")


def normalize_tax_id(raw: str) -> str:
    value = re.sub(r"[\s.\-/]", "", raw.upper())
    if value.startswith("ES") and len(value) == 11:
        value = value[2:]  # formato de NIF-IVA intracomunitario
    return value


def tax_id_kind(value: str) -> TaxIdKind | None:
    """Tipo de identificador si el formato y el control son correctos; si no, None."""
    value = normalize_tax_id(value)
    if _NIF_RE.match(value):
        return "nif" if _DNI_LETTERS[int(value[:8]) % 23] == value[8] else None
    if _NIE_RE.match(value):
        number = "XYZ".index(value[0]) * 10**7 + int(value[1:8])
        return "nie" if _DNI_LETTERS[number % 23] == value[8] else None
    if _CIF_RE.match(value):
        return "cif" if value[8] in _cif_controls(value[1:8]) else None
    return None


def is_valid_tax_id(value: str) -> bool:
    return tax_id_kind(value) is not None


def _cif_controls(digits: str) -> tuple[str, str]:
    total = 0
    for index, char in enumerate(digits):
        n = int(char)
        if index % 2 == 0:  # posiciones impares (1ª, 3ª…): se dobla y se suman las cifras
            n *= 2
            n = n // 10 + n % 10
        total += n
    control = (10 - total % 10) % 10
    return str(control), _CIF_CONTROL_LETTERS[control]


def cif_control(digits: str, letter_type: str) -> str:
    """Carácter de control para generar CIF de prueba (datasets)."""
    number, letter = _cif_controls(digits)
    # Entidades que usan letra (p. ej. organismos) o número (sociedades).
    return letter if letter_type in "KPQSNW" else number


def dni_letter(number: int) -> str:
    return _DNI_LETTERS[number % 23]
