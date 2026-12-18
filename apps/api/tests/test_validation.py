"""Comprobaciones deterministas de facturas e importes escritos por el usuario."""

from datetime import date
from decimal import Decimal

import pytest

from app.domain.money import parse_user_amount
from app.domain.validation import (
    DuplicateCandidate,
    InvoiceValues,
    TaxValues,
    ValidationContext,
    blocking,
    needs_acknowledgement,
    validate_invoice,
)

TODAY = date(2026, 12, 17)
D = Decimal


def good(**overrides: object) -> InvoiceValues:
    base = {
        "invoice_number": "2026-0001",
        "issue_date": date(2026, 11, 3),
        "due_date": date(2027, 1, 3),
        "supplier_name": "Papelería Ejemplo S.L.",
        "supplier_tax_id": "B40254252",
        "subtotal": D("100.00"),
        "tax_total": D("21.00"),
        "total": D("121.00"),
        "taxes": (TaxValues("iva", D("21"), D("100.00"), D("21.00")),),
    }
    base.update(overrides)
    return InvoiceValues(**base)  # type: ignore[arg-type]


def codes(values: InvoiceValues, ctx: ValidationContext | None = None) -> set[str]:
    return {a.code for a in validate_invoice(values, ctx or ValidationContext(today=TODAY))}


def test_consistent_invoice_has_no_alerts() -> None:
    assert codes(good()) == set()


def test_required_fields_block_confirmation() -> None:
    alerts = validate_invoice(
        good(supplier_name=None, issue_date=None, total=None), ValidationContext(today=TODAY)
    )
    assert {a.code for a in blocking(alerts)} == {
        "missing_supplier",
        "missing_issue_date",
        "missing_total",
    }


def test_totals_mismatch_suggests_expected_value() -> None:
    [alert] = [
        a
        for a in validate_invoice(good(total=D("120.00")), ValidationContext(today=TODAY))
        if a.code == "totals_mismatch"
    ]
    assert alert.severity == "warning"
    assert alert.details == {"expected": "121.00", "actual": "120.00"}


def test_one_cent_rounding_is_tolerated() -> None:
    assert "totals_mismatch" not in codes(good(total=D("121.01")))


def test_withholding_is_subtracted() -> None:
    values = good(
        withholding_total=D("15.00"),
        total=D("106.00"),
        taxes=(
            TaxValues("iva", D("21"), D("100.00"), D("21.00")),
            TaxValues("irpf", D("15"), D("100.00"), D("15.00")),
        ),
    )
    assert codes(values) == set()


def test_tax_line_amount_must_match_base_and_rate() -> None:
    values = good(taxes=(TaxValues("iva", D("21"), D("100.00"), D("12.00")),))
    found = validate_invoice(values, ValidationContext(today=TODAY))
    line = next(a for a in found if a.code == "tax_line_mismatch")
    assert line.details["expected"] == "21.00"
    assert line.field == "taxes.0.amount"
    assert "tax_total_mismatch" in {a.code for a in found}


def test_incomplete_tax_line_blocks_and_suggests_base() -> None:
    values = good(taxes=(TaxValues("iva", D("21"), None, D("21.00")),))
    [alert] = [
        a
        for a in validate_invoice(values, ValidationContext(today=TODAY))
        if a.code == "incomplete_tax_line"
    ]
    assert alert.severity == "error"
    assert alert.details["suggested_base"] == "100.00"


def test_bases_must_add_up_to_subtotal() -> None:
    values = good(
        subtotal=D("110.00"),
        tax_total=D("22.00"),
        total=D("132.00"),
        taxes=(
            TaxValues("iva", D("21"), D("100.00"), D("21.00")),
            TaxValues("iva", D("10"), D("5.00"), D("0.50")),
        ),
    )
    assert "bases_mismatch" in codes(values)


def test_identifiers() -> None:
    assert "invalid_supplier_tax_id" in codes(good(supplier_tax_id="B40254253"))
    assert "missing_supplier_tax_id" in codes(good(supplier_tax_id=None))
    assert "invalid_iban" in codes(good(supplier_iban="ES0055681518844729405576"))
    assert "missing_invoice_number" in codes(good(invoice_number=None))


def test_dates() -> None:
    assert "issue_date_in_future" in codes(good(issue_date=date(2027, 1, 1)))
    assert "due_before_issue" in codes(good(due_date=date(2026, 10, 1)))
    assert "due_date_passed" in codes(good(due_date=date(2026, 12, 1)))


def test_unusual_vat_rate_is_informative_only() -> None:
    values = good(
        taxes=(TaxValues("iva", D("18"), D("100.00"), D("18.00")),),
        tax_total=D("18.00"),
        total=D("118.00"),
    )
    found = validate_invoice(values, ValidationContext(today=TODAY))
    assert [a.severity for a in found if a.code == "unusual_vat_rate"] == ["info"]
    assert not blocking(found)


def test_duplicates_and_iban_change_come_from_context() -> None:
    ctx = ValidationContext(
        today=TODAY,
        duplicates=(DuplicateCandidate("abc", "validated", date(2026, 11, 3)),),
        known_supplier_iban="ES3755681518844729405576",
    )
    values = good(supplier_iban="ES2152477647258771884133")
    found = validate_invoice(values, ctx)
    assert {a.code for a in needs_acknowledgement(found)} >= {"possible_duplicate", "iban_changed"}
    iban = next(a for a in found if a.code == "iban_changed")
    # Ni el mensaje ni los detalles repiten el IBAN completo registrado.
    assert iban.details == {"known_iban_last4": "5576"}
    assert "ES37" not in iban.message


def test_same_iban_with_spaces_is_not_a_change() -> None:
    ctx = ValidationContext(today=TODAY, known_supplier_iban="ES37 5568 1518 8447 2940 5576")
    assert "iban_changed" not in codes(good(supplier_iban="ES3755681518844729405576"), ctx)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1234,56", "1234.56"),
        ("1.234,56", "1234.56"),
        ("1234.56", "1234.56"),
        ("1,234.56", "1234.56"),
        ("-12,5", "-12.50"),
        ("1.234", "1234.00"),
        ("12.5", "12.50"),
        ("121,00 €", "121.00"),
        ("1.234.567,89", "1234567.89"),
    ],
)
def test_user_amounts(raw: str, expected: str) -> None:
    assert parse_user_amount(raw) == Decimal(expected)


@pytest.mark.parametrize(
    "raw", ["", "abc", "1,234", "1.2345", "12,345", "1.23.4", "1e5", "1000000000000,00"]
)
def test_ambiguous_or_invalid_user_amounts_are_rejected(raw: str) -> None:
    with pytest.raises(ValueError):
        parse_user_amount(raw)
