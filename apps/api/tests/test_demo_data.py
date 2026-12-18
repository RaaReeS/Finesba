"""Datos de la demo: cantidades, reparto, ficticios y legibles por las reglas."""

from collections import Counter
from datetime import date

import pytest

from app.demo.data import build
from app.demo.pdf import WATERMARK, render
from app.domain.iban import is_valid_iban
from app.domain.tax_ids import is_valid_tax_id
from app.extraction.rules import RulesExtractor
from app.pipeline.text import extract_text

DAYS = [date(2026, 12, 18), date(2027, 1, 3), date(2026, 3, 31), date(2028, 2, 29)]


class NoOcr:
    def recognize(self, image: object) -> list[str]:
        raise AssertionError("los PDF de la demo tienen texto: no hace falta OCR")


@pytest.mark.parametrize("today", DAYS)
def test_amounts_distribution_and_dates(today: date) -> None:
    data = build(today)
    assert len(data.suppliers) == 15 and len(data.invoices) == 50
    kinds = Counter(i.kind for i in data.invoices)
    assert kinds == {"validated": 42, "review": 8}
    assert len({i.supplier.key for i in data.invoices}) == 15
    assert all(i.issue <= today for i in data.invoices)
    confirmed = [i for i in data.invoices if i.kind == "validated"]
    assert len({(i.issue.year, i.issue.month) for i in confirmed}) == 12
    payments = Counter(i.payment for i in confirmed)
    assert payments["paid"] > 30 and payments["pending"] >= 2
    overdue = [i for i in confirmed if i.payment == "pending" and i.due and i.due < today]
    assert overdue  # hay vencidas para enseñar
    assert len({i.supplier.category_slug for i in data.invoices}) >= 9


def test_identifiers_are_valid_and_names_obviously_fictitious() -> None:
    data = build(DAYS[0])
    assert is_valid_tax_id(data.customer_tax_id)
    for s in data.suppliers:
        assert is_valid_tax_id(s.tax_id) and is_valid_iban(s.iban)
        assert any(
            w in s.name for w in ("Demo", "Ejemplo", "Ficticia", "Ficticio", "Prueba", "Modelo")
        )
    assert build(DAYS[0]).suppliers == data.suppliers  # determinista


def test_intentional_errors_and_duplicates() -> None:
    data = build(DAYS[0])
    review = [i for i in data.invoices if i.kind == "review"]
    assert sum(1 for i in review if i.printed_total_delta) == 1
    assert sum(1 for i in review if i.printed_tax_id and not is_valid_tax_id(i.printed_tax_id)) == 1
    assert sum(1 for i in review if i.printed_iban and i.printed_iban != i.supplier.iban) == 1
    numbers = Counter((i.supplier.key, i.number) for i in data.invoices if i.copy_of is None)
    assert [k for k, n in numbers.items() if n > 1] == [("telefonia", review[5].number)]
    [copy] = [i for i in review if i.copy_of is not None]
    assert data.invoices[copy.copy_of].kind == "validated"  # type: ignore[index]
    assert all(i.lesson for i in review)


def test_rules_read_the_demo_pdfs() -> None:
    data = build(DAYS[0])
    for inv in data.invoices:
        if inv.copy_of is not None:
            continue
        pdf = render(inv, data.customer_tax_id)
        document = extract_text(pdf, "application/pdf", NoOcr())
        assert WATERMARK in document.text
        result = RulesExtractor().extract(document).data
        assert result.invoice_number == inv.number
        assert result.issue_date == inv.issue
        assert result.total == inv.total + inv.printed_total_delta
        assert [(t.kind, t.base) for t in result.taxes][:1] == (
            [("iva", inv.subtotal)] if inv.vat_rate else []
        )
        if not inv.printed_tax_id:
            assert result.supplier_tax_id == inv.supplier.tax_id
            # Incluye «Telecomunicaciones…», que antes se descartaba por empezar por «tel».
            assert result.supplier_name == inv.supplier.name
