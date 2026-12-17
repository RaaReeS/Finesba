"""Evaluación del extractor contra el dataset de facturas ficticias.

Uso:
    python -m app.extraction.evaluation [--dataset ../../datasets] [--report ruta.md]

Métricas por campo, sobre los documentos evaluados:
- Precisión: de los valores que el extractor devolvió, cuántos son correctos.
  Un valor incorrecto es lo más dañino (dato falso con apariencia de bueno).
- Cobertura (recall): de los valores impresos en la factura, cuántos se extrajeron bien.
- Exactitud: documentos en los que el campo coincide, contando `null` = `null`.
"""

import argparse
import json
import re
import time
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.domain.files import detect_mime
from app.extraction.rules import RulesExtractor
from app.extraction.schema import SCALAR_FIELDS, ExtractionResult, enforce_evidence
from app.pipeline.text import DocumentUnreadableError, OcrEngine, TesseractOcr, extract_text

FIELDS: tuple[str, ...] = (*SCALAR_FIELDS, "taxes")


def default_dataset() -> Path:
    """`datasets/` en la raíz del repositorio (no existe dentro de la imagen Docker)."""
    parents = Path(__file__).resolve().parents
    return parents[4] / "datasets" if len(parents) > 4 else Path("datasets")


@dataclass
class FieldStats:
    total: int = 0
    correct: int = 0
    predicted: int = 0
    expected: int = 0
    correct_present: int = 0
    wrong: int = 0  # valor devuelto distinto del esperado

    @property
    def precision(self) -> float | None:
        return self.correct_present / self.predicted if self.predicted else None

    @property
    def recall(self) -> float | None:
        return self.correct_present / self.expected if self.expected else None

    @property
    def accuracy(self) -> float:
        return self.correct / self.total if self.total else 0.0


@dataclass
class DocumentOutcome:
    name: str
    source: str
    mismatches: dict[str, tuple[Any, Any]]  # campo -> (esperado, obtenido)
    error: str | None = None
    seconds: float = 0.0


@dataclass
class Report:
    group: str
    fields: dict[str, FieldStats] = field(default_factory=lambda: {f: FieldStats() for f in FIELDS})
    documents: list[DocumentOutcome] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)

    @property
    def perfect(self) -> int:
        return sum(1 for d in self.documents if not d.mismatches and d.error is None)


def _norm_text(value: str) -> str:
    text = unicodedata.normalize("NFKC", value).casefold()
    return re.sub(r"\s+", " ", text).strip(" .,:;-")


def _canonical(name: str, value: Any) -> Any:
    if value is None:
        return None
    if name == "taxes":
        return sorted(
            (
                t["kind"],
                *(
                    None if t.get(k) is None else Decimal(str(t[k]))
                    for k in ("rate", "base", "amount")
                ),
            )
            for t in value
        )
    if name in ("subtotal", "tax_total", "withholding_total", "total"):
        return Decimal(str(value))
    if name in ("issue_date", "due_date"):
        return value if isinstance(value, date) else date.fromisoformat(value)
    if name in ("invoice_number", "supplier_tax_id", "customer_tax_id", "supplier_iban"):
        return re.sub(r"\s", "", str(value)).upper()
    return _norm_text(str(value))


def compare(expected: dict[str, Any], result: ExtractionResult) -> dict[str, tuple[Any, Any]]:
    got = result.data.model_dump(mode="json")
    mismatches: dict[str, tuple[Any, Any]] = {}
    for name in FIELDS:
        exp = _canonical(name, expected.get(name))
        obt = _canonical(name, got.get(name))
        if name == "taxes":
            exp = exp or None
            obt = obt or None
        if exp != obt:
            mismatches[name] = (expected.get(name), got.get(name))
    return mismatches


def _accumulate(report: Report, expected: dict[str, Any], result: ExtractionResult) -> None:
    got = result.data.model_dump(mode="json")
    mismatches = compare(expected, result)
    for name in FIELDS:
        stats = report.fields[name]
        exp_present = bool(expected.get(name))
        got_present = bool(got.get(name))
        stats.total += 1
        stats.expected += exp_present
        stats.predicted += got_present
        if name not in mismatches:
            stats.correct += 1
            stats.correct_present += got_present
        elif got_present:
            stats.wrong += 1


def run(dataset: Path, ocr: OcrEngine | None) -> list[Report]:
    extractor = RulesExtractor()
    reports = {
        "pdf_text": Report("PDF digitales"),
        "ocr": Report("Escaneos (OCR)"),
        "control": Report("Maquetaciones de control (no usadas para ajustar las reglas)"),
    }
    for path in sorted((dataset / "invoices").iterdir()):
        expected_path = dataset / "expected" / f"{path.name}.json"
        if not expected_path.exists():
            continue
        expected = json.loads(expected_path.read_text(encoding="utf-8"))
        data = path.read_bytes()
        mime = detect_mime(data) or "application/octet-stream"
        group = "pdf_text" if mime == "application/pdf" else "ocr"
        if "control" in path.name:
            group = "control"
        report = reports[group]
        if group == "ocr" and ocr is None:
            report.skipped.append(path.name)
            continue
        started = time.perf_counter()
        try:
            document = extract_text(data, mime, ocr or TesseractOcr())
        except DocumentUnreadableError as exc:
            report.documents.append(DocumentOutcome(path.name, group, {}, error=exc.code))
            for stats in report.fields.values():
                stats.total += 1
            continue
        result = enforce_evidence(extractor.extract(document), document.numbered_lines())
        _accumulate(report, expected, result)
        report.documents.append(
            DocumentOutcome(
                path.name,
                document.source,
                compare(expected, result),
                seconds=time.perf_counter() - started,
            )
        )
    return [r for r in reports.values() if r.documents or r.skipped]


def _pct(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:.0f} %"


FIELD_LABELS = {
    "invoice_number": "Número de factura",
    "issue_date": "Fecha de emisión",
    "due_date": "Vencimiento",
    "supplier_name": "Proveedor",
    "supplier_tax_id": "NIF/CIF proveedor",
    "supplier_iban": "IBAN",
    "customer_name": "Cliente",
    "customer_tax_id": "NIF/CIF cliente",
    "currency": "Moneda",
    "subtotal": "Base imponible",
    "tax_total": "Total impuestos",
    "withholding_total": "Retención",
    "total": "Total",
    "taxes": "Líneas de impuestos",
}


def render_markdown(reports: Iterable[Report], *, generated: str) -> str:
    out = [
        "# Evaluación de la extracción por reglas",
        "",
        f"> Generado automáticamente por `python -m app.extraction.evaluation` ({generated}).",
        "> No editar a mano.",
        "",
        "**Cómo leer estas cifras.** El dataset son facturas **ficticias generadas por el",
        "propio proyecto** (`datasets/generate.py`). Las reglas se ajustaron viendo 6 de sus",
        "maquetaciones, así que esos resultados son optimistas: sirven como prueba de",
        "regresión, no como medida de la precisión con facturas reales, que tienen muchas",
        "más variantes. Las *maquetaciones de control* no se usaron para ajustar las reglas",
        "y dan una idea más honesta de cómo se comporta ante un formato nuevo.",
        "",
        "- **Precisión**: de los valores devueltos, % correctos (lo erróneo es lo peor).",
        "- **Cobertura**: de los valores impresos en la factura, % extraídos correctamente.",
        "- **Exactitud**: documentos en los que el campo coincide (incluye «no aparece» = `null`).",
        "",
    ]
    for report in reports:
        out.append(f"## {report.group}")
        out.append("")
        if report.skipped and not report.documents:
            out.append(
                f"No evaluado: {len(report.skipped)} documentos omitidos porque Tesseract no está "
                "instalado en este equipo. Ejecuta la evaluación en Docker o en CI."
            )
            out.append("")
            continue
        n = len(report.documents)
        errors = sum(1 for d in report.documents if d.error)
        share = report.perfect / n * 100
        out.append(
            f"Documentos: {n} · sin ningún fallo: {report.perfect} ({share:.0f} %)"
            + (f" · ilegibles: {errors}" if errors else "")
        )
        out.append("")
        out.append("| Campo | Precisión | Cobertura | Exactitud | Valores erróneos |")
        out.append("|---|---:|---:|---:|---:|")
        for name, stats in report.fields.items():
            out.append(
                f"| {FIELD_LABELS[name]} | {_pct(stats.precision)} | {_pct(stats.recall)} | "
                f"{_pct(stats.accuracy)} | {stats.wrong} |"
            )
        out.append("")
        failures = [d for d in report.documents if d.mismatches or d.error]
        if failures:
            out.append("<details><summary>Diferencias por documento</summary>")
            out.append("")
            for doc in failures:
                if doc.error:
                    out.append(f"- `{doc.name}`: ilegible ({doc.error})")
                    continue
                parts = [
                    f"{FIELD_LABELS[k]}: esperado `{e}`, obtenido `{g}`"
                    for k, (e, g) in doc.mismatches.items()
                ]
                out.append(f"- `{doc.name}`: " + "; ".join(parts))
            out.append("")
            out.append("</details>")
            out.append("")
    return "\n".join(out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=None)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    ocr = TesseractOcr() if TesseractOcr.available() else None
    reports = run(args.dataset or default_dataset(), ocr)
    markdown = render_markdown(reports, generated=date.today().isoformat())
    if args.report:
        args.report.write_text(markdown + "\n", encoding="utf-8")
        print(f"Informe escrito en {args.report}")
    else:
        print(markdown)


if __name__ == "__main__":
    main()
