"""Generadores de archivos: CSV, Excel, JSON e informe PDF.

Funciones puras (sin base de datos), para probarlas en unitarios.

Seguridad: los textos vienen de las facturas (de un documento que no controlamos o
de lo que escribe el usuario). Nunca se interpretan:
- CSV y Excel: un texto que empiece por `=`, `+`, `-`, `@`, tabulador o retorno se
  neutraliza para que la hoja de cálculo no lo ejecute como fórmula (inyección de
  fórmulas / CSV injection). En CSV se antepone un apóstrofo; en Excel la celda se
  guarda como texto con el «prefijo de comilla» nativo.
- PDF: los textos se escapan antes de pasarlos a ReportLab, cuyo `Paragraph`
  interpreta etiquetas (`<img src=…>` podría leer archivos del servidor).
"""

import csv
import io
import json
from collections import defaultdict
from collections.abc import Iterable
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from app.exports.model import ExportInvoice, ExportMeta

ExportFormat = Literal["csv", "xlsx", "json", "pdf"]

MEDIA_TYPES: dict[ExportFormat, str] = {
    "csv": "text/csv; charset=utf-8",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "json": "application/json",
    "pdf": "application/pdf",
}

# Caracteres con los que una hoja de cálculo empieza una fórmula (OWASP, CSV Injection).
FORMULA_TRIGGERS = ("=", "+", "-", "@", "\t", "\r", "\n")

# Columnas comunes a CSV y Excel: (título, tipo).
Kind = Literal["text", "date", "money"]
COLUMNS: tuple[tuple[str, Kind], ...] = (
    ("Número", "text"),
    ("Fecha de emisión", "date"),
    ("Vencimiento", "date"),
    ("Proveedor", "text"),
    ("NIF/CIF del proveedor", "text"),
    ("Categoría", "text"),
    ("Estado", "text"),
    ("Pago", "text"),
    ("Fecha de pago", "date"),
    ("Base imponible", "money"),
    ("Impuestos", "money"),
    ("Retenciones", "money"),
    ("Total", "money"),
    ("Moneda", "text"),
    ("Etiquetas", "text"),
    ("Notas", "text"),
)


def _values(inv: ExportInvoice) -> tuple[str | date | Decimal | None, ...]:
    return (
        inv.invoice_number,
        inv.issue_date,
        inv.due_date,
        inv.supplier_name,
        inv.supplier_tax_id,
        inv.category,
        inv.status_label,
        inv.payment_label,
        inv.paid_at,
        inv.subtotal,
        inv.tax_total,
        inv.withholding_total,
        inv.total,
        inv.currency,
        ", ".join(inv.tags),
        inv.notes,
    )


def neutralize_formula(text: str) -> str:
    """Texto seguro para una celda de CSV: nunca empieza como una fórmula."""
    return "'" + text if text.startswith(FORMULA_TRIGGERS) else text


def _es_money(value: Decimal) -> str:
    """1234.5 → «1234,50» (sin separador de miles: lo lee bien Excel en español)."""
    return f"{value:.2f}".replace(".", ",")


def _es_date(value: date) -> str:
    return value.strftime("%d/%m/%Y")


# ---------------------------------------------------------------------------------
# CSV
# ---------------------------------------------------------------------------------
def to_csv(meta: ExportMeta) -> bytes:
    """CSV para Excel en español: separador `;`, coma decimal, fechas dd/mm/aaaa y BOM.

    Los importes los genera el sistema (Decimal) y no se neutralizan: un importe
    negativo debe seguir siendo un número. Solo se neutralizan los textos.
    """
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n", quoting=csv.QUOTE_MINIMAL)
    writer.writerow([title for title, _ in COLUMNS])
    for inv in meta.invoices:
        row: list[str] = []
        for (_, kind), value in zip(COLUMNS, _values(inv), strict=True):
            if value is None:
                row.append("")
            elif kind == "money" and isinstance(value, Decimal):
                row.append(_es_money(value))
            elif kind == "date" and isinstance(value, date):
                row.append(_es_date(value))
            else:
                row.append(neutralize_formula(str(value)))
        writer.writerow(row)
    # BOM: sin él, Excel en Windows abre el UTF-8 como Latin-1 y rompe las tildes.
    return ("\ufeff" + buffer.getvalue()).encode("utf-8")


# ---------------------------------------------------------------------------------
# Excel
# ---------------------------------------------------------------------------------
MONEY_FORMAT = "#,##0.00"
DATE_FORMAT = "DD/MM/YYYY"
HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill("solid", fgColor="1E3A8A")


def _text_cell(ws: Worksheet, row: int, col: int, text: str) -> None:
    """Celda de texto que Excel nunca evalúa como fórmula."""
    cell = ws.cell(row=row, column=col, value=ILLEGAL_CHARACTERS_RE.sub("", text))
    cell.data_type = "s"  # texto, aunque empiece por «=»: openpyxl no escribe una fórmula
    if text.startswith(FORMULA_TRIGGERS):
        # Equivale a escribir un apóstrofo delante en Excel: se ve el texto tal cual.
        cell.quotePrefix = True


def _header(ws: Worksheet, titles: Iterable[str], widths: Iterable[int]) -> None:
    for col, (title, width) in enumerate(zip(titles, widths, strict=True), start=1):
        cell = ws.cell(row=1, column=col, value=title)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(vertical="center")
        ws.column_dimensions[get_column_letter(col)].width = width
    ws.freeze_panes = "A2"


def _write(ws: Worksheet, row: int, col: int, kind: Kind, value: Any) -> None:
    if value is None or value == "":
        return
    if kind == "money":
        cell = ws.cell(row=row, column=col, value=value)  # número de verdad (Decimal)
        cell.number_format = MONEY_FORMAT
    elif kind == "date":
        cell = ws.cell(row=row, column=col, value=value)
        cell.number_format = DATE_FORMAT
    else:
        _text_cell(ws, row, col, str(value))


def to_xlsx(meta: ExportMeta) -> bytes:
    """Libro con tres hojas: Facturas, Impuestos (una fila por línea) e Información."""
    wb = Workbook()
    wb.remove(wb.worksheets[0])  # la hoja vacía que crea openpyxl
    ws = wb.create_sheet("Facturas")
    widths = (16, 12, 12, 32, 16, 22, 20, 12, 12, 14, 14, 14, 14, 8, 24, 40)
    _header(ws, (title for title, _ in COLUMNS), widths)
    for r, inv in enumerate(meta.invoices, start=2):
        for c, ((_, kind), value) in enumerate(zip(COLUMNS, _values(inv), strict=True), start=1):
            _write(ws, r, c, kind, value)
    if meta.invoices:
        ws.auto_filter.ref = f"A1:{get_column_letter(len(COLUMNS))}{len(meta.invoices) + 1}"

    taxes = wb.create_sheet("Impuestos")
    tax_columns: tuple[tuple[str, Kind], ...] = (
        ("Número", "text"),
        ("Fecha de emisión", "date"),
        ("Proveedor", "text"),
        ("Impuesto", "text"),
        ("Tipo (%)", "money"),
        ("Base", "money"),
        ("Cuota", "money"),
        ("Moneda", "text"),
    )
    _header(taxes, (t for t, _ in tax_columns), (16, 12, 32, 22, 10, 14, 14, 8))
    r = 2
    for inv in meta.invoices:
        for tax in inv.taxes:
            values = (
                inv.invoice_number,
                inv.issue_date,
                inv.supplier_name,
                tax.label,
                tax.rate,
                tax.base,
                tax.amount,
                inv.currency,
            )
            for c, ((_, kind), value) in enumerate(zip(tax_columns, values, strict=True), 1):
                _write(taxes, r, c, kind, value)
            r += 1

    info = wb.create_sheet("Información")
    info.column_dimensions["A"].width = 24
    info.column_dimensions["B"].width = 70
    lines = [
        ("Exportado de", "Finesba"),
        ("Organización", meta.organization),
        ("Fecha", meta.generated_at.strftime("%d/%m/%Y %H:%M")),
        ("Facturas", str(len(meta.invoices))),
        *meta.filters,
        ("Importes", "En la moneda de cada factura; no se convierten."),
    ]
    for i, (label, value) in enumerate(lines, start=1):
        info.cell(row=i, column=1, value=label).font = Font(bold=True)
        _text_cell(info, i, 2, value)

    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


# ---------------------------------------------------------------------------------
# JSON
# ---------------------------------------------------------------------------------
def _money(value: Decimal | None) -> str | None:
    # Texto, como en el API: un número JSON se leería como coma flotante.
    return None if value is None else f"{value:.2f}"


def _iso(value: date | None) -> str | None:
    return None if value is None else value.isoformat()


def to_json(meta: ExportMeta) -> bytes:
    """JSON para otros programas: fechas ISO 8601 e importes como texto con punto."""
    document = {
        "exported_at": meta.generated_at.isoformat(),
        "organization": meta.organization,
        "filters": {label: value for label, value in meta.filters},
        "count": len(meta.invoices),
        "invoices": [
            {
                "id": str(inv.id),
                "invoice_number": inv.invoice_number,
                "issue_date": _iso(inv.issue_date),
                "due_date": _iso(inv.due_date),
                "supplier": {"name": inv.supplier_name, "tax_id": inv.supplier_tax_id},
                "category": inv.category,
                "status": inv.status,
                "payment_status": inv.payment_status if inv.status == "validated" else None,
                "paid_at": _iso(inv.paid_at),
                "currency": inv.currency,
                "subtotal": _money(inv.subtotal),
                "tax_total": _money(inv.tax_total),
                "withholding_total": _money(inv.withholding_total),
                "total": _money(inv.total),
                "taxes": [
                    {
                        "kind": t.kind,
                        "rate": _money(t.rate),
                        "base": _money(t.base),
                        "amount": _money(t.amount),
                    }
                    for t in inv.taxes
                ],
                "tags": list(inv.tags),
                "notes": inv.notes,
                "created_at": inv.created_at.isoformat(),
            }
            for inv in meta.invoices
        ],
    }
    return json.dumps(document, ensure_ascii=False, indent=2).encode("utf-8")


# ---------------------------------------------------------------------------------
# Informe PDF
# ---------------------------------------------------------------------------------
def _fmt_money(value: Decimal | None, currency: str = "EUR") -> str:
    if value is None:
        return "—"
    sign = "-" if value < 0 else ""
    integer, decimals = f"{abs(value):.2f}".split(".")
    groups = f"{int(integer):,}".replace(",", ".")
    symbol = "€" if currency == "EUR" else currency
    return f"{sign}{groups},{decimals} {symbol}"


def totals_by_currency(invoices: Iterable[ExportInvoice]) -> dict[str, dict[str, Decimal]]:
    """Sumas por moneda (Decimal): nunca se suman importes de monedas distintas."""
    sums: dict[str, dict[str, Decimal]] = defaultdict(
        lambda: {"subtotal": Decimal(0), "tax_total": Decimal(0), "total": Decimal(0)}
    )
    for inv in invoices:
        bucket = sums[inv.currency]
        bucket["subtotal"] += inv.subtotal or 0
        bucket["tax_total"] += inv.tax_total or 0
        bucket["total"] += inv.total or 0
    return dict(sums)


def _ranking(invoices: Iterable[ExportInvoice], key: str) -> list[tuple[str, int, Decimal]]:
    """Total en euros por categoría o proveedor, de mayor a menor."""
    groups: dict[str, tuple[int, Decimal]] = {}
    for inv in invoices:
        if inv.currency != "EUR":
            continue
        name = (inv.category or "Sin categoría") if key == "category" else inv.supplier_name
        name = name or "Sin proveedor"
        count, total = groups.get(name, (0, Decimal(0)))
        groups[name] = (count + 1, total + (inv.total or 0))
    return sorted(((n, c, t) for n, (c, t) in groups.items()), key=lambda x: (-x[2], x[0].lower()))


def to_pdf(meta: ExportMeta) -> bytes:
    """Informe en A4 horizontal: resumen, totales por categoría y proveedor, y detalle."""
    # Importación diferida: ReportLab tarda en cargar y solo hace falta aquí.
    from reportlab.lib import colors  # type: ignore[import-untyped]
    from reportlab.lib.pagesizes import A4, landscape  # type: ignore[import-untyped]
    from reportlab.lib.styles import ParagraphStyle  # type: ignore[import-untyped]
    from reportlab.lib.units import mm  # type: ignore[import-untyped]
    from reportlab.platypus import (  # type: ignore[import-untyped]
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    navy = colors.HexColor("#1E3A8A")
    grid = colors.HexColor("#D4D8E0")
    muted = colors.HexColor("#5B6472")
    base = ParagraphStyle("base", fontName="Helvetica", fontSize=8.5, leading=11)
    small = ParagraphStyle("small", parent=base, fontSize=7.5, leading=9.5)
    note = ParagraphStyle("note", parent=base, textColor=muted)
    title = ParagraphStyle("title", parent=base, fontName="Helvetica-Bold", fontSize=16, leading=20)
    h2 = ParagraphStyle(
        "h2", parent=base, fontName="Helvetica-Bold", fontSize=11, leading=14, spaceBefore=8
    )

    def p(text: str | None, style: ParagraphStyle = base) -> Paragraph:
        # Siempre escapado: el texto viene de las facturas y Paragraph interpreta etiquetas.
        return Paragraph(escape(text or ""), style)

    def table(data: list[list[Any]], widths: list[float], numeric_from: int) -> Table:
        t = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), navy),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("LINEBELOW", (0, 0), (-1, -1), 0.4, grid),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("ALIGN", (numeric_from, 0), (-1, -1), "RIGHT"),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]
            )
        )
        return t

    invoices = meta.invoices
    story: list[Any] = [
        p("Informe de facturas", title),
        p(f"{meta.organization} · generado el {meta.generated_at:%d/%m/%Y a las %H:%M}", note),
        Spacer(1, 4 * mm),
    ]
    for label, value in meta.filters:
        story.append(Paragraph(f"<b>{escape(label)}:</b> {escape(value)}", base))
    unconfirmed = sum(1 for inv in invoices if inv.status != "validated")
    if unconfirmed:
        story.append(
            p(
                f"Incluye {unconfirmed} factura(s) sin confirmar: sus datos pueden no ser "
                "correctos hasta que se revisen.",
                note,
            )
        )

    story.append(p("Resumen", h2))
    if not invoices:
        story.append(p("No hay facturas con estos filtros.", note))
    else:
        summary: list[list[Any]] = [["Moneda", "Facturas", "Base imponible", "Impuestos", "Total"]]
        counts: dict[str, int] = defaultdict(int)
        for inv in invoices:
            counts[inv.currency] += 1
        for currency, sums in sorted(totals_by_currency(invoices).items()):
            summary.append(
                [
                    currency,
                    str(counts[currency]),
                    _fmt_money(sums["subtotal"], currency),
                    _fmt_money(sums["tax_total"], currency),
                    _fmt_money(sums["total"], currency),
                ]
            )
        story.append(table(summary, [25 * mm, 25 * mm, 40 * mm, 40 * mm, 40 * mm], 1))

        for heading, key in (
            ("Por categoría (euros)", "category"),
            ("Por proveedor (euros)", "supplier"),
        ):
            ranking = _ranking(invoices, key)
            if not ranking:
                continue
            story.append(p(heading, h2))
            rows: list[list[Any]] = [["Nombre", "Facturas", "Total"]]
            rows += [[p(name), str(count), _fmt_money(total)] for name, count, total in ranking]
            story.append(table(rows, [110 * mm, 25 * mm, 40 * mm], 1))

        story.append(p("Detalle", h2))
        detail: list[list[Any]] = [
            [
                "Emisión",
                "Número",
                "Proveedor",
                "Categoría",
                "Estado",
                "Pago",
                "Base",
                "Impuestos",
                "Total",
            ]
        ]
        for inv in invoices:
            detail.append(
                [
                    inv.issue_date.strftime("%d/%m/%Y") if inv.issue_date else "—",
                    p(inv.invoice_number or "—", small),
                    p(inv.supplier_name or "—", small),
                    p(inv.category or "Sin categoría", small),
                    p(inv.status_label, small),
                    p(inv.payment_label or "—", small),
                    _fmt_money(inv.subtotal, inv.currency),
                    _fmt_money(inv.tax_total, inv.currency),
                    _fmt_money(inv.total, inv.currency),
                ]
            )
        story.append(
            table(
                detail,
                [20 * mm, 30 * mm, 52 * mm, 36 * mm, 30 * mm, 18 * mm, 28 * mm, 25 * mm, 28 * mm],
                6,
            )
        )

    def footer(canvas: Any, doc: Any) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(muted)
        canvas.drawString(15 * mm, 8 * mm, "Finesba · informe generado con los datos registrados")
        canvas.drawRightString(282 * mm, 8 * mm, f"Página {doc.page}")
        canvas.restoreState()

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=14 * mm,
        bottomMargin=16 * mm,
        title="Informe de facturas",
        author="Finesba",
    )
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()


def render(fmt: ExportFormat, meta: ExportMeta) -> bytes:
    return {"csv": to_csv, "xlsx": to_xlsx, "json": to_json, "pdf": to_pdf}[fmt](meta)


def filename(fmt: ExportFormat, when: datetime) -> str:
    stem = "finesba-informe" if fmt == "pdf" else "finesba-facturas"
    return f"{stem}-{when:%Y-%m-%d}.{fmt}"
