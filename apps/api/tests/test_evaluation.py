"""Evaluación sobre el dataset ficticio (`datasets/`): prueba de regresión del extractor.

Los umbrales protegen lo conseguido: si un cambio en las reglas empeora un
campo, este test falla. No miden la precisión con facturas reales.

Para regenerar el informe (desde apps/api):
    python -m app.extraction.evaluation --report ../../docs/evaluacion-extraccion.md
"""

from pathlib import Path

import pytest

from app.extraction.evaluation import FIELDS, Report, default_dataset, render_markdown, run
from app.pipeline.text import TesseractOcr

DATASET = default_dataset()
MONEY = ("subtotal", "tax_total", "withholding_total", "total")

pytestmark = pytest.mark.skipif(
    not (DATASET / "expected").is_dir(), reason="dataset no disponible (datasets/expected)"
)


@pytest.fixture(scope="module")
def reports() -> dict[str, Report]:
    ocr = TesseractOcr() if TesseractOcr.available() else None
    return {r.group: r for r in run(DATASET, ocr)}


def _group(reports: dict[str, Report], prefix: str) -> Report:
    return next(r for name, r in reports.items() if name.startswith(prefix))


def test_dataset_size() -> None:
    expected = list((DATASET / "expected").glob("*.json"))
    assert len(expected) >= 20


def test_digital_pdfs(reports: dict[str, Report]) -> None:
    report = _group(reports, "PDF digitales")
    assert len(report.documents) >= 20
    for name in FIELDS:
        stats = report.fields[name]
        assert stats.wrong == 0, f"{name}: valores erróneos"
        assert stats.accuracy >= 0.95, f"{name}: exactitud {stats.accuracy:.0%}"


def test_unseen_layouts_never_get_amounts_wrong(reports: dict[str, Report]) -> None:
    """En maquetaciones no vistas puede faltar información, pero un importe devuelto es correcto."""
    report = _group(reports, "Maquetaciones de control")
    assert report.documents
    for name in MONEY:
        assert report.fields[name].wrong == 0, name


def test_scans(reports: dict[str, Report]) -> None:
    report = _group(reports, "Escaneos")
    if not report.documents:
        pytest.skip("Tesseract no está instalado: escaneos no evaluados")
    for name in MONEY:
        assert report.fields[name].wrong == 0, name
    assert report.fields["total"].accuracy >= 0.8


def test_report_renders(reports: dict[str, Report], tmp_path: Path) -> None:
    markdown = render_markdown(reports.values(), generated="test")
    assert "ficticias" in markdown
    assert "| Total |" in markdown
    (tmp_path / "informe.md").write_text(markdown, encoding="utf-8")
