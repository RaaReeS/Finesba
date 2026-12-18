"""Normalización de datos de organización (etiquetas, notas, proveedores, categorías)."""

import pytest
from pydantic import ValidationError

from app.schemas.management import BulkIn, CategoryIn, InvoiceDetailsIn, SupplierIn
from app.services.categories import slugify

NOW = "2026-12-18T10:00:00Z"


def test_tags_are_trimmed_lowercased_and_deduplicated() -> None:
    body = InvoiceDetailsIn(expected_updated_at=NOW, tags=[" Urgente", "URGENTE", "Q4  2026"])
    assert body.tags == ["urgente", "q4 2026"]


@pytest.mark.parametrize("tag", ["", "   ", "a,b", "x" * 31, "<script>"])
def test_invalid_tags(tag: str) -> None:
    with pytest.raises(ValidationError):
        InvoiceDetailsIn(expected_updated_at=NOW, tags=[tag])


def test_at_most_twenty_tags() -> None:
    with pytest.raises(ValidationError):
        InvoiceDetailsIn(expected_updated_at=NOW, tags=[f"t{i}" for i in range(21)])


def test_notes_keep_line_breaks() -> None:
    body = InvoiceDetailsIn(expected_updated_at=NOW, notes="  uno \r\n\r\n  dos   tres ")
    assert body.notes == "uno\n\ndos tres"
    assert InvoiceDetailsIn(expected_updated_at=NOW, notes="   ").notes is None
    with pytest.raises(ValidationError):
        InvoiceDetailsIn(expected_updated_at=NOW, notes="x" * 5001)


def test_only_sent_fields_are_marked() -> None:
    body = InvoiceDetailsIn(expected_updated_at=NOW, notes=None)
    assert body.model_fields_set == {"expected_updated_at", "notes"}


def test_bulk_requires_the_data_of_its_action() -> None:
    with pytest.raises(ValidationError):
        BulkIn(ids=["8f0e6a3e-1d1c-4f7e-9a8b-0c1d2e3f4a5b"], action="add_tag")
    with pytest.raises(ValidationError):
        BulkIn(ids=["8f0e6a3e-1d1c-4f7e-9a8b-0c1d2e3f4a5b"], action="mark_paid")
    with pytest.raises(ValidationError):
        BulkIn(ids=[], action="mark_pending")


def test_supplier_normalization() -> None:
    s = SupplierIn(name="  Bar   Pepe ", tax_id="b-12345678", iban="es91 2100 0418 4502 0005 1332")
    assert (s.name, s.tax_id, s.iban) == ("Bar Pepe", "B12345678", "ES9121000418450200051332")
    for bad in ({"name": ""}, {"name": "X", "iban": "ES00"}, {"name": "X", "email": "a@b"}):
        with pytest.raises(ValidationError):
            SupplierIn(**bad)


def test_category_color_and_slug() -> None:
    assert CategoryIn(name="Ocio", color="#aabbcc").color == "#aabbcc"
    with pytest.raises(ValidationError):
        CategoryIn(name="Ocio", color="red")
    assert slugify("Cafés y Té") == "cafes-y-te"
    assert slugify("  ¡¡Material de oficina!! ") == "material-de-oficina"
    assert slugify("€€€") == "categoria"
