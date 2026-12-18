# ruff: noqa: E501  (plantillas con datos tabulados: más legibles en una línea)
"""Genera el dataset de evaluación: facturas ficticias + resultados esperados.

Uso (desde la raíz, con el entorno del API):
    apps/api/.venv/Scripts/python datasets/generate.py      # Windows
    apps/api/.venv/bin/python datasets/generate.py          # Linux/macOS

Todo es ficticio y determinista (semilla fija): nombres inventados, direcciones
inexistentes, identificadores fiscales e IBAN generados al azar con un carácter
de control válido. No pretenden corresponder a ninguna persona ni empresa.

El resultado esperado de cada factura contiene SOLO lo que está impreso en ella:
si un dato no aparece (p. ej. la fecha de vencimiento), se espera `null`.
"""

import io
import json
import random
import sys
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any, ClassVar

import pymupdf
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "apps" / "api"))
from app.domain.iban import iban_check_digits  # noqa: E402
from app.domain.tax_ids import cif_control, dni_letter  # noqa: E402

OUT_DOCS = ROOT / "invoices"
OUT_EXPECTED = ROOT / "expected"
CENT = Decimal("0.01")
MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
          "septiembre", "octubre", "noviembre", "diciembre"]  # fmt: skip

rng = random.Random(2026)  # noqa: S311 (datos de prueba deterministas, no criptografía)


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def es(value: Decimal) -> str:
    """Formato español: 1.234,56"""
    sign = "-" if value < 0 else ""
    integer, decimals = f"{abs(value):.2f}".split(".")
    groups = []
    while integer:
        groups.insert(0, integer[-3:])
        integer = integer[:-3]
    return f"{sign}{'.'.join(groups)},{decimals}"


def new_cif(letter: str = "B") -> str:
    digits = f"{rng.randint(0, 9_999_999):07d}"
    return f"{letter}{digits}{cif_control(digits, letter)}"


def new_nif() -> str:
    number = rng.randint(10_000_000, 99_999_999)
    return f"{number}{dni_letter(number)}"


def new_iban() -> str:
    bban = "".join(str(rng.randint(0, 9)) for _ in range(20))
    return f"ES{iban_check_digits('ES', bban)}{bban}"


def grouped_iban(iban: str) -> str:
    return " ".join(iban[i : i + 4] for i in range(0, len(iban), 4))


COMPANY_WORDS = ["Papelería", "Suministros", "Talleres", "Distribuciones", "Consultoría",
                 "Limpiezas", "Imprenta", "Reformas", "Informática", "Transportes"]  # fmt: skip
COMPANY_TAGS = ["Ejemplo", "Ficticia", "Prueba", "Demo", "Modelo"]
PLACES = ["Norte", "Sur", "Levante", "Centro", "Atlántico", "Mediterráneo"]
LEGAL = ["S.L.", "S.A.", "S.L.U."]
FIRST = ["Marta", "Laura", "Javier", "Sergio", "Lucía", "Pablo", "Elena", "Carlos"]
LAST = ["Prueba", "Ejemplo", "Ficticio", "Modelo"]
STREETS = ["C/ Inventada", "Avda. de la Prueba", "Plaza Ficticia", "C/ del Ejemplo"]
CITIES = [("28000", "Madrid"), ("08000", "Barcelona"), ("46000", "Valencia"), ("41000", "Sevilla")]
ITEMS = [("Papel A4 80 g (paquete)", "4.50"), ("Tóner impresora", "39.90"), ("Hora de consultoría", "55.00"),
         ("Mantenimiento mensual", "120.00"), ("Licencia de software", "18.00"), ("Material de oficina", "12.35"),
         ("Servicio de limpieza", "95.00"), ("Transporte de mercancía", "64.80"), ("Diseño de folleto", "240.00")]  # fmt: skip


def company() -> str:
    return f"{rng.choice(COMPANY_WORDS)} {rng.choice(COMPANY_TAGS)} {rng.choice(PLACES)} {rng.choice(LEGAL)}"


def person() -> str:
    return f"{rng.choice(FIRST)} {rng.choice(LAST)} {rng.choice(LAST)}"


def address() -> tuple[str, str]:
    cp, city = rng.choice(CITIES)
    return f"{rng.choice(STREETS)} {rng.randint(1, 120)}", f"{cp} {city}"


@dataclass
class Item:
    description: str
    quantity: Decimal
    price: Decimal
    rate: Decimal

    @property
    def total(self) -> Decimal:
        return money(self.quantity * self.price)


@dataclass
class Invoice:
    template: str
    supplier: str
    supplier_id: str
    supplier_addr: tuple[str, str]
    customer: str | None
    customer_id: str | None
    customer_addr: tuple[str, str]
    number: str
    issue: date
    due: date | None
    items: list[Item]
    irpf: Decimal | None = None
    recargo: Decimal | None = None
    iban: str | None = None
    printed: dict[str, Any] = field(default_factory=dict)

    def bases(self) -> dict[Decimal, Decimal]:
        result: dict[Decimal, Decimal] = {}
        for item in self.items:
            result[item.rate] = result.get(item.rate, Decimal(0)) + item.total
        return result

    @property
    def subtotal(self) -> Decimal:
        return sum((i.total for i in self.items), Decimal(0))

    def vat_lines(self) -> list[tuple[Decimal, Decimal, Decimal]]:
        return [
            (rate, base, money(base * rate / 100))
            for rate, base in sorted(self.bases().items(), reverse=True)
        ]

    @property
    def vat_total(self) -> Decimal:
        return sum((amount for _, _, amount in self.vat_lines()), Decimal(0))

    @property
    def recargo_amount(self) -> Decimal:
        return money(self.subtotal * self.recargo / 100) if self.recargo else Decimal(0)

    @property
    def irpf_amount(self) -> Decimal:
        return money(self.subtotal * self.irpf / 100) if self.irpf else Decimal(0)

    @property
    def total(self) -> Decimal:
        return self.subtotal + self.vat_total + self.recargo_amount - self.irpf_amount


def random_items(rates: list[Decimal]) -> list[Item]:
    items = []
    for _ in range(rng.randint(1, 4)):
        desc, price = rng.choice(ITEMS)
        items.append(Item(desc, Decimal(rng.randint(1, 12)), Decimal(price), rng.choice(rates)))
    return items


class Canvas:
    """Ayuda mínima para dibujar texto en una página A4 con PyMuPDF.

    Usa TextWriter con fuentes incrustadas: las fuentes base del PDF con
    codificación Latin-1 no contienen el símbolo €.
    """

    FONTS: ClassVar[dict[str, tuple[str, str]]] = {
        "helv": ("helv", "hebo"),
        "tiro": ("tiro", "tibo"),
        "cour": ("cour", "cobo"),
    }

    def __init__(self, font: str = "helv") -> None:
        self.doc = pymupdf.open()
        self.page = self.doc.new_page(width=595, height=842)
        self.font = font
        self._cache: dict[str, pymupdf.Font] = {}

    def _font(self, bold: bool) -> pymupdf.Font:
        name = self.FONTS[self.font][1 if bold else 0]
        if name not in self._cache:
            self._cache[name] = pymupdf.Font(name)
        return self._cache[name]

    def text(
        self,
        x: float,
        y: float,
        value: str,
        size: float = 10,
        bold: bool = False,
        right: bool = False,
    ) -> None:
        font = self._font(bold)
        if right:
            x -= font.text_length(value, fontsize=size)
        writer = pymupdf.TextWriter(self.page.rect)
        writer.append((x, y), value, font=font, fontsize=size)
        writer.write_text(self.page)

    def rule(self, y: float) -> None:
        self.page.draw_line((50, y), (545, y), color=(0.6, 0.6, 0.6), width=0.5)

    def save(self, path: Path) -> bytes:
        self.doc.set_metadata({"title": "Factura ficticia (dataset de evaluación de Finesba)"})
        self.doc.subset_fonts()
        data = self.doc.tobytes(garbage=4, deflate=True)
        path.write_bytes(data)
        return data


def items_table(c: Canvas, inv: Invoice, y: float, show_rate: bool = False) -> float:
    c.text(50, y, "Concepto", bold=True)
    c.text(330, y, "Cant.", bold=True, right=True)
    c.text(420, y, "Precio", bold=True, right=True)
    if show_rate:
        c.text(470, y, "IVA", bold=True, right=True)
    c.text(545, y, "Importe", bold=True, right=True)
    c.rule(y + 6)
    y += 22
    for item in inv.items:
        c.text(50, y, item.description)
        c.text(330, y, str(item.quantity))
        c.text(420, y, es(item.price), right=True)
        if show_rate:
            c.text(470, y, f"{item.rate}%", right=True)
        c.text(545, y, es(item.total), right=True)
        y += 16
    c.rule(y)
    return y + 24


# ---------------------------------------------------------------------------
# Plantillas: cada una imprime datos y anota en `printed` lo que ha impreso
# ---------------------------------------------------------------------------
def tpl_clasica(inv: Invoice, c: Canvas) -> None:
    p = inv.printed
    c.text(50, 70, inv.supplier, 15, bold=True)
    c.text(50, 88, inv.supplier_addr[0])
    c.text(50, 102, inv.supplier_addr[1])
    c.text(50, 116, f"CIF: {inv.supplier_id}")
    c.text(545, 70, "FACTURA", 18, bold=True, right=True)
    c.text(545, 92, f"Nº factura: {inv.number}", right=True)
    c.text(545, 106, f"Fecha: {inv.issue:%d/%m/%Y}", right=True)
    c.text(50, 160, "Cliente:", bold=True)
    c.text(50, 176, inv.customer or "")
    c.text(50, 190, f"NIF: {inv.customer_id}")
    c.text(50, 204, f"{inv.customer_addr[0]}, {inv.customer_addr[1]}")
    y = items_table(c, inv, 250)
    [(rate, base, amount)] = inv.vat_lines()
    c.text(400, y, "Base imponible")
    c.text(545, y, f"{es(base)} €", right=True)
    c.text(400, y + 16, f"IVA {rate}%")
    c.text(545, y + 16, f"{es(amount)} €", right=True)
    c.text(400, y + 36, "TOTAL", 12, bold=True)
    c.text(545, y + 36, f"{es(inv.total)} €", 12, bold=True, right=True)
    c.text(50, y + 90, f"Vencimiento: {inv.due:%d/%m/%Y}")
    c.text(50, y + 106, f"Pago por transferencia · IBAN: {grouped_iban(inv.iban or '')}")
    p.update(invoice_number=inv.number, issue_date=inv.issue, due_date=inv.due, supplier_name=inv.supplier,
             supplier_tax_id=inv.supplier_id, supplier_iban=inv.iban, customer_name=inv.customer,
             customer_tax_id=inv.customer_id, subtotal=base, tax_total=amount, total=inv.total,
             taxes=[("iva", rate, None, amount)])  # fmt: skip


def tpl_autonomo(inv: Invoice, c: Canvas) -> None:
    p = inv.printed
    issue = f"{inv.issue.day} de {MONTHS[inv.issue.month - 1]} de {inv.issue.year}"
    c.text(50, 70, inv.supplier, 14, bold=True)
    c.text(50, 86, f"NIF {inv.supplier_id}")
    c.text(50, 100, f"{inv.supplier_addr[0]} · {inv.supplier_addr[1]}")
    c.text(50, 140, f"Factura número: {inv.number}", 12, bold=True)
    c.text(50, 156, f"Fecha de emisión: {issue}")
    c.text(320, 140, f"Facturar a: {inv.customer}")
    c.text(320, 156, f"CIF: {inv.customer_id}")
    c.text(320, 170, inv.customer_addr[1])
    y = items_table(c, inv, 220)
    [(rate, base, amount)] = inv.vat_lines()
    c.text(360, y, "Base imponible")
    c.text(545, y, es(base), right=True)
    c.text(360, y + 16, f"IVA ({rate} %)")
    c.text(545, y + 16, es(amount), right=True)
    c.text(360, y + 32, f"Retención IRPF ({inv.irpf} %)")
    c.text(545, y + 32, f"-{es(inv.irpf_amount)}", right=True)
    c.text(360, y + 54, "Total a pagar", 12, bold=True)
    c.text(545, y + 54, f"{es(inv.total)} EUR", 12, bold=True, right=True)
    c.text(50, y + 100, f"Forma de pago: transferencia a {grouped_iban(inv.iban or '')}")
    p.update(invoice_number=inv.number, issue_date=inv.issue, due_date=None, supplier_name=inv.supplier,
             supplier_tax_id=inv.supplier_id, supplier_iban=inv.iban, customer_name=inv.customer,
             customer_tax_id=inv.customer_id, subtotal=base, tax_total=amount,
             withholding_total=inv.irpf_amount, total=inv.total,
             taxes=[("iva", rate, None, amount), ("irpf", inv.irpf, None, inv.irpf_amount)])  # fmt: skip


def tpl_tabla(inv: Invoice, c: Canvas) -> None:
    p = inv.printed
    c.text(545, 60, inv.supplier, 13, bold=True, right=True)
    c.text(545, 76, f"C.I.F. {inv.supplier_id}", right=True)
    c.text(545, 90, f"{inv.supplier_addr[0]}, {inv.supplier_addr[1]}", right=True)
    c.text(50, 60, "FACTURA", 20, bold=True)
    c.text(50, 84, f"Factura Nº {inv.number}")
    c.text(50, 98, f"Fecha {inv.issue:%d-%m-%Y}")
    c.text(50, 112, f"Fecha de vencimiento {inv.due:%d-%m-%Y}")
    c.text(50, 150, "DATOS DEL CLIENTE", bold=True)
    c.text(50, 166, f"{inv.customer}")
    c.text(50, 180, f"NIF/CIF: {inv.customer_id}")
    y = items_table(c, inv, 230, show_rate=True)
    c.text(250, y, "Base imponible", bold=True)
    c.text(370, y, "Tipo", bold=True)
    c.text(470, y, "Cuota", bold=True)
    y += 16
    taxes = []
    for rate, base, amount in inv.vat_lines():
        c.text(320, y, es(base), right=True)
        c.text(390, y, f"{rate}%", right=True)
        c.text(500, y, es(amount), right=True)
        taxes.append(("iva", rate, base, amount))
        y += 14
    c.text(330, y + 10, "Subtotal")
    c.text(545, y + 10, es(inv.subtotal), right=True)
    c.text(330, y + 26, "Total IVA")
    c.text(545, y + 26, es(inv.vat_total), right=True)
    c.text(330, y + 46, "TOTAL FACTURA", 12, bold=True)
    c.text(545, y + 46, f"{es(inv.total)} €", 12, bold=True, right=True)
    p.update(invoice_number=inv.number, issue_date=inv.issue, due_date=inv.due, supplier_name=inv.supplier,
             supplier_tax_id=inv.supplier_id, supplier_iban=None, customer_name=inv.customer,
             customer_tax_id=inv.customer_id, subtotal=inv.subtotal, tax_total=inv.vat_total,
             total=inv.total, taxes=taxes)  # fmt: skip


def tpl_simplificada(inv: Invoice, c: Canvas) -> None:
    p = inv.printed
    c.font = "cour"
    [(rate, _base, amount)] = inv.vat_lines()
    c.text(60, 60, inv.supplier, 11, bold=True)
    c.text(60, 74, f"CIF {inv.supplier_id}")
    c.text(60, 88, inv.supplier_addr[1])
    c.text(60, 116, "FACTURA SIMPLIFICADA", bold=True)
    c.text(60, 130, f"Nº factura: {inv.number}")
    c.text(60, 144, f"Fecha: {inv.issue:%d/%m/%y}")
    y = 175
    for item in inv.items:
        c.text(60, y, f"{item.quantity} x {item.description[:22]}")
        c.text(330, y, es(item.total), right=True)
        y += 14
    c.text(60, y + 12, "TOTAL (IVA incluido)", bold=True)
    c.text(330, y + 12, f"{es(inv.total)} €", bold=True, right=True)
    c.text(60, y + 28, f"IVA {rate}% incluido: {es(amount)}")
    c.text(60, y + 50, "Gracias por su visita")
    p.update(invoice_number=inv.number, issue_date=inv.issue, due_date=None, supplier_name=inv.supplier,
             supplier_tax_id=inv.supplier_id, supplier_iban=None, customer_name=None, customer_tax_id=None,
             subtotal=None, tax_total=amount, total=inv.total, taxes=[("iva", rate, None, amount)])  # fmt: skip


def tpl_recargo(inv: Invoice, c: Canvas) -> None:
    p = inv.printed
    c.font = "tiro"
    [(rate, base, amount)] = inv.vat_lines()
    c.text(50, 70, inv.supplier, 15, bold=True)
    c.text(50, 88, f"{inv.supplier_addr[0]} - {inv.supplier_addr[1]} - CIF {inv.supplier_id}")
    c.text(50, 130, "Destinatario:", bold=True)
    c.text(140, 130, inv.customer or "")
    c.text(50, 146, f"DNI {inv.customer_id}")
    c.text(350, 130, f"Número de factura: {inv.number}")
    c.text(350, 146, f"Fecha de expedición: {inv.issue:%d.%m.%Y}")
    c.text(350, 162, f"Vence: {inv.due:%d.%m.%Y}")
    y = items_table(c, inv, 210)
    c.text(330, y, "Base imponible")
    c.text(545, y, es(base), right=True)
    c.text(330, y + 16, f"I.V.A. {rate}%")
    c.text(545, y + 16, es(amount), right=True)
    c.text(330, y + 32, f"Recargo de equivalencia {inv.recargo}%")
    c.text(545, y + 32, es(inv.recargo_amount), right=True)
    c.text(330, y + 54, "Importe total", 12, bold=True)
    c.text(545, y + 54, f"{es(inv.total)} €", 12, bold=True, right=True)
    p.update(invoice_number=inv.number, issue_date=inv.issue, due_date=inv.due, supplier_name=inv.supplier,
             supplier_tax_id=inv.supplier_id, supplier_iban=None, customer_name=inv.customer,
             customer_tax_id=inv.customer_id, subtotal=base, tax_total=None, total=inv.total,
             taxes=[("iva", rate, None, amount), ("recargo_equivalencia", inv.recargo, None, inv.recargo_amount)])  # fmt: skip


def tpl_iso(inv: Invoice, c: Canvas) -> None:
    p = inv.printed
    [(rate, base, amount)] = inv.vat_lines()
    c.text(50, 70, inv.supplier, 14, bold=True)
    c.text(50, 86, f"VAT: ES{inv.supplier_id}")
    c.text(50, 120, f"Invoice No.: {inv.number}")
    c.text(50, 134, f"Invoice date: {inv.issue:%Y-%m-%d}")
    c.text(50, 148, f"Due date: {inv.due:%Y-%m-%d}")
    c.text(330, 120, "Bill to:", bold=True)
    c.text(330, 134, inv.customer or "")
    c.text(330, 148, f"VAT: ES{inv.customer_id}")
    y = items_table(c, inv, 200)
    c.text(360, y, "Subtotal")
    c.text(545, y, f"{es(base)} €", right=True)
    c.text(360, y + 16, f"IVA {rate}%")
    c.text(545, y + 16, f"{es(amount)} €", right=True)
    c.text(360, y + 36, "Total EUR", 12, bold=True)
    c.text(545, y + 36, es(inv.total), 12, bold=True, right=True)
    p.update(invoice_number=inv.number, issue_date=inv.issue, due_date=inv.due, supplier_name=inv.supplier,
             supplier_tax_id=inv.supplier_id, supplier_iban=None, customer_name=inv.customer,
             customer_tax_id=inv.customer_id, subtotal=base, tax_total=amount, total=inv.total,
             taxes=[("iva", rate, None, amount)])  # fmt: skip


def tpl_control_moderna(inv: Invoice, c: Canvas) -> None:
    """Control: etiquetas en una fila y valores en la siguiente, importes con prefijo EUR."""
    p = inv.printed
    [(rate, base, amount)] = inv.vat_lines()
    month = MONTHS[inv.issue.month - 1][:3]
    c.text(50, 60, "Factura", 22, bold=True)
    c.text(50, 100, "Nº de factura", bold=True)
    c.text(200, 100, "Fecha", bold=True)
    c.text(350, 100, "Forma de pago", bold=True)
    c.text(50, 116, inv.number)
    c.text(200, 116, f"{inv.issue.day:02d} {month} {inv.issue.year}")
    c.text(350, 116, "Transferencia")
    c.text(50, 160, "Cliente", bold=True)
    c.text(50, 176, inv.customer or "")
    c.text(50, 190, f"NIF {inv.customer_id}")
    y = items_table(c, inv, 230)
    c.text(360, y, "Base imponible")
    c.text(545, y, f"EUR {es(base)}", right=True)
    c.text(360, y + 16, f"IVA {rate}%")
    c.text(545, y + 16, f"EUR {es(amount)}", right=True)
    c.text(360, y + 36, "Total", 12, bold=True)
    c.text(545, y + 36, f"EUR {es(inv.total)}", 12, bold=True, right=True)
    c.text(
        50, 780, f"Emitida por {inv.supplier} · CIF {inv.supplier_id} · {inv.supplier_addr[1]}", 8
    )
    p.update(invoice_number=inv.number, issue_date=inv.issue, due_date=None, supplier_name=inv.supplier,
             supplier_tax_id=inv.supplier_id, supplier_iban=None, customer_name=inv.customer,
             customer_tax_id=inv.customer_id, subtotal=base, tax_total=amount, total=inv.total,
             taxes=[("iva", rate, None, amount)])  # fmt: skip


def tpl_control_servicios(inv: Invoice, c: Canvas) -> None:
    """Control: bloque «Razón social / NIF-IVA», «Importe neto», «Cuota IVA», «Total a abonar»."""
    p = inv.printed
    [(rate, base, amount)] = inv.vat_lines()
    c.text(50, 60, "Razón social: " + inv.supplier, 11, bold=True)
    c.text(50, 76, f"NIF-IVA: ES{inv.supplier_id}")
    c.text(50, 90, f"Domicilio: {inv.supplier_addr[0]}, {inv.supplier_addr[1]}")
    c.text(380, 60, f"FACTURA {inv.number}", 12, bold=True)
    c.text(380, 76, f"Emitida el {inv.issue:%d/%m/%Y}")
    c.text(380, 90, f"Pagadera antes del {inv.due:%d/%m/%Y}")
    c.text(50, 140, "Cliente / Customer:", bold=True)
    c.text(50, 156, f"{inv.customer} ({inv.customer_id})")
    y = items_table(c, inv, 200)
    c.text(360, y, "Importe neto")
    c.text(545, y, es(base), right=True)
    c.text(360, y + 16, f"Cuota IVA {rate} %")
    c.text(545, y + 16, es(amount), right=True)
    c.text(360, y + 36, "Total a abonar", 12, bold=True)
    c.text(545, y + 36, f"{es(inv.total)} €", 12, bold=True, right=True)
    p.update(invoice_number=inv.number, issue_date=inv.issue, due_date=inv.due, supplier_name=inv.supplier,
             supplier_tax_id=inv.supplier_id, supplier_iban=None, customer_name=inv.customer,
             customer_tax_id=inv.customer_id, subtotal=base, tax_total=amount, total=inv.total,
             taxes=[("iva", rate, None, amount)])  # fmt: skip


# Maquetaciones de control: NO se usan para ajustar las reglas (ver docs/evaluacion-extraccion.md).
CONTROL_TEMPLATES = {
    "control-moderna": tpl_control_moderna,
    "control-servicios": tpl_control_servicios,
}

TEMPLATES = {
    "clasica": tpl_clasica, "autonomo": tpl_autonomo, "tabla": tpl_tabla,
    "simplificada": tpl_simplificada, "recargo": tpl_recargo, "iso": tpl_iso,
}  # fmt: skip


def make_invoice(template: str, n: int) -> Invoice:
    issue = date(2026, 1, 1) + timedelta(days=rng.randint(0, 330))
    multi = template == "tabla"
    rates = (
        [Decimal(21), Decimal(10)]
        if multi
        else [rng.choice([Decimal(21), Decimal(10), Decimal(4)])]
    )
    items = random_items(rates)
    if multi and len({i.rate for i in items}) < 2:
        items.append(Item("Producto alimentario", Decimal(3), Decimal("2.75"), Decimal(10)))
        items.append(Item("Servicio técnico", Decimal(1), Decimal("80.00"), Decimal(21)))
    is_person = template in ("autonomo",)
    numbers = {
        "clasica": f"{issue.year}-{n:04d}", "autonomo": f"F-{issue.year}-{n:03d}", "tabla": f"A{n:05d}",
        "simplificada": f"T{n:06d}", "recargo": f"{n:03d}/{issue.year % 100}", "iso": f"INV-{n:04d}",
        "control-moderna": f"FAC-{issue.year}{n:04d}", "control-servicios": f"S{issue.year % 100}/{n:03d}",
    }  # fmt: skip
    return Invoice(
        template=template,
        supplier=person() if is_person else company(),
        supplier_id=new_nif() if is_person else new_cif(rng.choice("AB")),
        supplier_addr=address(),
        customer=None
        if template == "simplificada"
        else (person() if template == "recargo" else company()),
        customer_id=None
        if template == "simplificada"
        else (new_nif() if template == "recargo" else new_cif()),
        customer_addr=address(),
        number=numbers[template],
        issue=issue,
        due=issue + timedelta(days=rng.choice([15, 30, 60])),
        items=items,
        irpf=Decimal(rng.choice([7, 15])) if template == "autonomo" else None,
        recargo=Decimal("5.2")
        if template == "recargo" and rates[0] == 21
        else (
            Decimal("1.4")
            if template == "recargo" and rates[0] == 10
            else (Decimal("0.5") if template == "recargo" else None)
        ),
        iban=new_iban() if template in ("clasica", "autonomo") else None,
    )


def to_json(value: Any) -> Any:
    if isinstance(value, Decimal):
        return f"{value:.2f}"
    if isinstance(value, date):
        return value.isoformat()
    return value


def expected(inv: Invoice) -> dict[str, Any]:
    p = inv.printed
    data = {k: to_json(v) for k, v in p.items() if k != "taxes"}
    data.setdefault("withholding_total", None)
    data["currency"] = "EUR"
    data["taxes"] = [
        {"kind": k, "rate": to_json(r), "base": to_json(b), "amount": to_json(a)}
        for k, r, b, a in p["taxes"]
    ]
    return data


def scan(pdf: bytes, path: Path, fmt: str) -> None:
    """Simula un escaneo: 150 ppp, ligera inclinación, desenfoque y ruido."""
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        pix = doc.load_page(0).get_pixmap(dpi=150, colorspace=pymupdf.csGRAY)
    image = Image.frombytes("L", (pix.width, pix.height), pix.samples)
    image = image.rotate(
        rng.uniform(-1.2, 1.2), expand=True, fillcolor=255, resample=Image.Resampling.BICUBIC
    )
    image = image.filter(ImageFilter.GaussianBlur(0.6))
    noise = Image.effect_noise(image.size, 18)
    image = Image.blend(image, noise, 0.08)
    buffer = io.BytesIO()
    if fmt == "jpg":
        image.save(buffer, format="JPEG", quality=80)
    else:
        # 16 niveles de gris: el PNG pesa mucho menos y sigue pareciendo un escaneo.
        image.point(lambda v: v // 16 * 17).save(buffer, format="PNG", optimize=True)
    path.write_bytes(buffer.getvalue())


def main() -> None:
    OUT_DOCS.mkdir(exist_ok=True)
    OUT_EXPECTED.mkdir(exist_ok=True)
    for old in [*OUT_DOCS.iterdir(), *OUT_EXPECTED.iterdir()]:
        old.unlink()
    index = 0
    scans = {
        "clasica": "png",
        "autonomo": "jpg",
        "tabla": "png",
        "recargo": "jpg",
        "iso": "png",
        "simplificada": "jpg",
    }
    for template in TEMPLATES:
        for variant in range(4):
            index += 1
            inv = make_invoice(template, index * 7 + variant)
            canvas = Canvas()
            TEMPLATES[template](inv, canvas)
            name = f"{index:03d}-{template}"
            pdf = canvas.save(OUT_DOCS / f"{name}.pdf")
            truth = expected(inv)
            (OUT_EXPECTED / f"{name}.pdf.json").write_text(
                newline="\n",
                data=json.dumps(truth, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            if variant == 0:  # una versión escaneada de cada plantilla
                ext = scans[template]
                scan(pdf, OUT_DOCS / f"{name}-escaneo.{ext}", ext)
                (OUT_EXPECTED / f"{name}-escaneo.{ext}.json").write_text(
                    newline="\n",
                    data=json.dumps(truth, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
    for template, draw in CONTROL_TEMPLATES.items():
        for _ in range(2):
            index += 1
            inv = make_invoice(template, index * 7)
            canvas = Canvas()
            draw(inv, canvas)
            name = f"{index:03d}-{template}"
            canvas.save(OUT_DOCS / f"{name}.pdf")
            (OUT_EXPECTED / f"{name}.pdf.json").write_text(
                newline="\n",
                data=json.dumps(expected(inv), ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
    print(f"{len(list(OUT_DOCS.iterdir()))} documentos generados en {OUT_DOCS}")


if __name__ == "__main__":
    main()
