"""Piezas deterministas del dominio: importes, identificadores fiscales, IBAN y fechas."""

from datetime import date
from decimal import Decimal

import pytest

from app.domain.dates import find_dates
from app.domain.iban import iban_check_digits, is_valid_iban
from app.domain.money import find_amounts, parse_amount
from app.domain.tax_ids import (
    cif_control,
    dni_letter,
    is_valid_tax_id,
    normalize_tax_id,
    tax_id_kind,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1.234,56", "1234.56"),
        ("1234,56 €", "1234.56"),
        ("1,234.56", "1234.56"),
        ("120.00", "120.00"),
        ("-150,00", "-150.00"),
        ("1 234,50", "1234.50"),
        ("145 €", "145.00"),
        ("0,10", "0.10"),
        ("12.345.678,90", "12345678.90"),
    ],
)
def test_parse_amount(raw: str, expected: str) -> None:
    assert parse_amount(raw) == Decimal(expected)


def test_decimal_arithmetic_is_exact() -> None:
    assert parse_amount("0,10") + parse_amount("0,20") == Decimal("0.30")  # type: ignore[operator]


def test_find_amounts_ignores_percentages_dates_and_references() -> None:
    line = "IVA 21 % s/ 120,00 · 25,20 € · Fecha 03/11/2026 · Ref 2026"
    assert [value for value, _ in find_amounts(line)] == [Decimal("120.00"), Decimal("25.20")]
    assert find_amounts("Tipo 21,00%") == []
    assert find_amounts("CP 28001 Madrid") == []


def test_tax_ids() -> None:
    number = 12345678
    nif = f"{number}{dni_letter(number)}"
    assert tax_id_kind(nif) == "nif"
    assert tax_id_kind(nif[:-1] + "A") is None  # letra de control incorrecta
    assert tax_id_kind("X1234567L") == "nie"
    cif = "B1234567" + cif_control("1234567", "B")
    assert tax_id_kind(cif) == "cif"
    assert tax_id_kind(f"ES{cif}") == "cif"  # NIF-IVA intracomunitario
    assert not is_valid_tax_id("B12345670" if cif != "B12345670" else "B12345671")
    assert normalize_tax_id("b-1234567.8") == "B12345678"


def test_iban() -> None:
    bban = "21000418450200051332"
    iban = f"ES{iban_check_digits('ES', bban)}{bban}"
    assert is_valid_iban(iban)
    assert is_valid_iban(" ".join(iban[i : i + 4] for i in range(0, 24, 4)))
    assert not is_valid_iban(iban[:-1] + ("0" if iban[-1] != "0" else "1"))
    assert not is_valid_iban("ES12")


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("Fecha: 03/11/2026", date(2026, 11, 3)),
        ("Fecha 3-11-26", date(2026, 11, 3)),
        ("Fecha de emisión: 5 de octubre de 2026", date(2026, 10, 5)),
        ("Date 2026-11-03", date(2026, 11, 3)),
        ("Vence el 1 dic. 2026", date(2026, 12, 1)),
    ],
)
def test_find_dates(line: str, expected: date) -> None:
    assert find_dates(line)[0][0] == expected


def test_invalid_dates_ignored() -> None:
    assert find_dates("31/02/2026") == []
    assert find_dates("Tel. 91 123 45 67") == []
