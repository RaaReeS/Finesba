"""PDF de las facturas de la demo (PyMuPDF), con un aviso visible de que son ficticias.

Maquetación «clásica» como la del dataset de evaluación: la que mejor leen las reglas.
"""

from typing import ClassVar

import pymupdf

from app.demo.data import CUSTOMER_NAME, DemoInvoice

WATERMARK = "Documento ficticio generado para la demostración de Finesba. No es una factura real."


def es(value: object) -> str:
    """1234.5 → «1.234,50»."""
    integer, decimals = f"{value:.2f}".split(".")
    return f"{int(integer):,}".replace(",", ".") + "," + decimals


def grouped(iban: str) -> str:
    return " ".join(iban[i : i + 4] for i in range(0, len(iban), 4))


class _Canvas:
    FONTS: ClassVar[dict[bool, str]] = {False: "helv", True: "hebo"}

    def __init__(self) -> None:
        self.doc = pymupdf.open()
        self.page = self.doc.new_page(width=595, height=842)
        self._fonts = {bold: pymupdf.Font(name) for bold, name in self.FONTS.items()}

    def text(
        self,
        x: float,
        y: float,
        value: str,
        size: float = 10,
        bold: bool = False,
        right: bool = False,
        color: tuple[float, float, float] = (0, 0, 0),
    ) -> None:
        font = self._fonts[bold]
        if right:
            x -= font.text_length(value, fontsize=size)
        writer = pymupdf.TextWriter(self.page.rect, color=color)
        writer.append((x, y), value, font=font, fontsize=size)
        writer.write_text(self.page)

    def rule(self, y: float) -> None:
        self.page.draw_line((50, y), (545, y), color=(0.6, 0.6, 0.6), width=0.5)

    def bytes(self) -> bytes:
        self.doc.set_metadata(
            {"title": "Factura ficticia (demostración de Finesba)", "producer": "Finesba demo"}
        )
        self.doc.subset_fonts()
        return self.doc.tobytes(garbage=4, deflate=True)


def render(inv: DemoInvoice, customer_tax_id: str) -> bytes:
    s = inv.supplier
    c = _Canvas()
    c.text(50, 70, s.name, 15, bold=True)
    c.text(50, 88, s.street)
    c.text(50, 102, s.city)
    c.text(50, 116, f"CIF: {inv.printed_tax_id or s.tax_id}")
    c.text(545, 70, "FACTURA", 18, bold=True, right=True)
    c.text(545, 92, f"Nº factura: {inv.number}", right=True)
    c.text(545, 106, f"Fecha: {inv.issue:%d/%m/%Y}", right=True)
    c.text(50, 160, "Cliente:", bold=True)
    c.text(50, 176, CUSTOMER_NAME)
    c.text(50, 190, f"NIF: {customer_tax_id}")
    c.text(50, 204, "C/ de la Demostración 1, 28000 Madrid")

    y = 250.0
    c.text(50, y, "Concepto", bold=True)
    c.text(330, y, "Cant.", bold=True, right=True)
    c.text(420, y, "Precio", bold=True, right=True)
    c.text(545, y, "Importe", bold=True, right=True)
    c.rule(y + 6)
    y += 22
    for line in inv.lines:
        c.text(50, y, line.description)
        c.text(330, y, str(line.quantity), right=True)
        c.text(420, y, es(line.price), right=True)
        c.text(545, y, es(line.amount), right=True)
        y += 16
    c.rule(y)
    y += 24

    c.text(400, y, "Base imponible")
    c.text(545, y, f"{es(inv.subtotal)} €", right=True)
    y += 16
    if inv.vat_rate:
        c.text(330, y, f"IVA {inv.vat_rate}% sobre {es(inv.subtotal)} €")
        c.text(545, y, f"{es(inv.vat)} €", right=True)
    else:
        c.text(400, y, "Operación exenta de IVA")
    y += 16
    if inv.irpf_rate:
        c.text(330, y, f"Retención IRPF {inv.irpf_rate}% sobre {es(inv.subtotal)} €")
        c.text(545, y, f"-{es(inv.irpf)} €", right=True)
        y += 16
    c.text(400, y + 4, "TOTAL", 12, bold=True)
    c.text(545, y + 4, f"{es(inv.total + inv.printed_total_delta)} €", 12, bold=True, right=True)

    y += 58
    if inv.due:
        c.text(50, y, f"Vencimiento: {inv.due:%d/%m/%Y}")
    c.text(50, y + 16, f"Pago por transferencia · IBAN: {grouped(inv.printed_iban or s.iban)}")
    c.text(50, 800, WATERMARK, 8, color=(0.45, 0.45, 0.45))
    return c.bytes()
