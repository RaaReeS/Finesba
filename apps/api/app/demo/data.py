"""Datos ficticios de la demo: deterministas (semilla fija) y relativos a la fecha de hoy.

Todo es inventado: nombres con «Demo», «Ejemplo», «Ficticia», «Prueba» o «Modelo»,
direcciones inexistentes y NIF/CIF e IBAN generados al azar con el carácter de
control correcto, sin relación con ningún titular real.
"""

import calendar
import random
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from app.domain.iban import iban_check_digits
from app.domain.tax_ids import is_valid_tax_id

CENT = Decimal("0.01")
SEED = 20261218
CUSTOMER_NAME = "Empresa Demo Ficticia S.L."


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _cif(rng: random.Random) -> str:
    """CIF con formato y control válidos (se prueba cada carácter de control posible)."""
    while True:
        body = f"B{rng.randint(10_000_000, 99_999_999) // 10:07d}"
        for control in "0123456789ABCDEFGHIJ":
            if is_valid_tax_id(body + control):
                return body + control


def _iban(rng: random.Random) -> str:
    bban = f"{rng.randint(0, 10**20 - 1):020d}"
    return f"ES{iban_check_digits('ES', bban)}{bban}"


@dataclass(frozen=True)
class DemoSupplier:
    key: str
    name: str
    tax_id: str
    iban: str
    street: str
    city: str
    category_slug: str
    vat_rate: Decimal | None  # None: operación exenta (seguros)
    irpf_rate: Decimal | None
    items: tuple[tuple[str, Decimal], ...]


@dataclass(frozen=True)
class DemoLine:
    description: str
    quantity: Decimal
    price: Decimal

    @property
    def amount(self) -> Decimal:
        return money(self.quantity * self.price)


@dataclass
class DemoInvoice:
    supplier: DemoSupplier
    number: str
    issue: date
    due: date | None
    lines: list[DemoLine]
    vat_rate: Decimal | None
    irpf_rate: Decimal | None
    kind: Literal["validated", "review"]
    payment: Literal["pending", "paid"] = "pending"
    paid_at: date | None = None
    # Errores intencionados (solo en el PDF de las facturas «review»).
    printed_total_delta: Decimal = Decimal(0)
    printed_tax_id: str | None = None
    printed_iban: str | None = None
    copy_of: int | None = None  # mismo PDF que otra factura (duplicado exacto)
    lesson: str = ""  # qué enseña esta factura en la demo
    extra: dict[str, str] = field(default_factory=dict)

    @property
    def subtotal(self) -> Decimal:
        return sum((line.amount for line in self.lines), Decimal(0))

    @property
    def vat(self) -> Decimal:
        return money(self.subtotal * self.vat_rate / 100) if self.vat_rate else Decimal(0)

    @property
    def irpf(self) -> Decimal:
        return money(self.subtotal * self.irpf_rate / 100) if self.irpf_rate else Decimal(0)

    @property
    def total(self) -> Decimal:
        return self.subtotal + self.vat - self.irpf


D = Decimal
SUPPLIER_SPECS: list[
    tuple[str, str, str, str, str, Decimal | None, Decimal | None, tuple[tuple[str, Decimal], ...]]
] = [
    (
        "alquiler",
        "Alquileres Demo Centro S.L.",
        "C/ Inventada 12",
        "alquiler",
        "28000 Madrid",
        D(21),
        D(19),
        (("Alquiler de oficina", D("850.00")),),
    ),
    (
        "telefonia",
        "Telecomunicaciones Ficticias Norte S.A.",
        "Avda. de la Prueba 4",
        "telecomunicaciones",
        "08000 Barcelona",
        D(21),
        None,
        (("Tarifa fibra y móvil empresa", D("59.90")),),
    ),
    (
        "energia",
        "Energía Ejemplo Levante S.L.",
        "Plaza Ficticia 7",
        "suministros",
        "46000 Valencia",
        D(21),
        None,
        (("Suministro eléctrico del periodo", D("118.40")),),
    ),
    (
        "gestoria",
        "Gestoría Ficticia Mediterráneo S.L.P.",
        "C/ del Ejemplo 30",
        "servicios-profesionales",
        "41000 Sevilla",
        D(21),
        D(15),
        (("Asesoría fiscal y contable trimestral", D("360.00")),),
    ),
    (
        "papeleria",
        "Papelería Ejemplo Sur S.L.",
        "C/ Inventada 85",
        "material-oficina",
        "41000 Sevilla",
        D(21),
        None,
        (("Papel A4 80 g (paquete)", D("4.50")), ("Tóner impresora", D("39.90"))),
    ),
    (
        "informatica",
        "Informática Demo Atlántico S.L.",
        "Avda. de la Prueba 101",
        "tecnologia",
        "28000 Madrid",
        D(21),
        None,
        (("Portátil 14 pulgadas", D("749.00")), ("Monitor 27 pulgadas", D("219.00"))),
    ),
    (
        "transportes",
        "Transportes Prueba Centro S.L.",
        "Plaza Ficticia 2",
        "transporte",
        "28000 Madrid",
        D(21),
        None,
        (("Transporte de mercancía", D("95.00")),),
    ),
    (
        "catering",
        "Catering Ejemplo Norte S.L.",
        "C/ del Ejemplo 9",
        "alimentacion",
        "08000 Barcelona",
        D(10),
        None,
        (("Menú para reunión (por persona)", D("18.50")),),
    ),
    (
        "publicidad",
        "Publicidad Modelo Sur S.L.",
        "C/ Inventada 3",
        "marketing",
        "46000 Valencia",
        D(21),
        None,
        (("Campaña en redes sociales", D("420.00")),),
    ),
    (
        "seguros",
        "Seguros Ficticios Levante S.A.",
        "Avda. de la Prueba 50",
        "seguros",
        "46000 Valencia",
        None,
        None,
        (("Prima anual seguro de oficina", D("312.00")),),
    ),
    (
        "mantenimiento",
        "Mantenimientos Demo Atlántico S.L.",
        "Plaza Ficticia 19",
        "mantenimiento",
        "41000 Sevilla",
        D(21),
        None,
        (("Revisión de climatización", D("140.00")),),
    ),
    (
        "limpieza",
        "Limpiezas Ejemplo Mediterráneo S.L.",
        "C/ del Ejemplo 44",
        "otros",
        "08000 Barcelona",
        D(21),
        None,
        (("Limpieza de oficina (mensual)", D("180.00")),),
    ),
    (
        "software",
        "Software Ficticio Centro S.L.",
        "Avda. de la Prueba 8",
        "tecnologia",
        "28000 Madrid",
        D(21),
        None,
        (("Licencia de software de gestión (mensual)", D("29.00")),),
    ),
    (
        "mensajeria",
        "Mensajería Prueba Norte S.L.",
        "C/ Inventada 61",
        "transporte",
        "08000 Barcelona",
        D(21),
        None,
        (("Envío urgente nacional", D("12.40")),),
    ),
    (
        "formacion",
        "Formación Modelo Sur S.L.",
        "Plaza Ficticia 33",
        "servicios-profesionales",
        "46000 Valencia",
        D(21),
        None,
        (("Curso de Excel avanzado (por alumno)", D("95.00")),),
    ),
]


def _month_day(today: date, months_ago: int, day: int) -> date:
    year, month = today.year, today.month - months_ago
    while month < 1:
        month += 12
        year -= 1
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


@dataclass
class DemoData:
    customer_tax_id: str
    suppliers: list[DemoSupplier]
    invoices: list[DemoInvoice]


def build(today: date) -> DemoData:
    """15 proveedores y 50 facturas: 42 confirmadas en 12 meses y 8 por revisar."""
    rng = random.Random(SEED)  # noqa: S311 - datos ficticios reproducibles, no seguridad
    customer_tax_id = _cif(rng)
    suppliers = [
        DemoSupplier(key, name, _cif(rng), _iban(rng), street, city, cat, vat, irpf, items)
        for key, name, street, cat, city, vat, irpf, items in SUPPLIER_SPECS
    ]
    by_key = {s.key: s for s in suppliers}
    counters: dict[str, int] = {}

    def number(s: DemoSupplier, issue: date) -> str:
        counters[s.key] = counters.get(s.key, 0) + 1
        prefix = "".join(w[0] for w in s.name.split()[:2]).upper()
        return f"{prefix}-{issue.year}-{counters[s.key] + 100:04d}"

    def lines(s: DemoSupplier, big: bool = False) -> list[DemoLine]:
        out = []
        for description, price in s.items:
            quantity = D(1) if len(s.items) == 1 and not big else D(rng.randint(1, 6))
            out.append(DemoLine(description, quantity, price))
        return out

    invoices: list[DemoInvoice] = []

    def confirmed(key: str, issue: date, days_to_pay: int = 30) -> DemoInvoice:
        s = by_key[key]
        inv = DemoInvoice(
            supplier=s,
            number=number(s, issue),
            issue=issue,
            due=issue + timedelta(days=days_to_pay),
            lines=lines(s, big=key in {"catering", "papeleria", "mensajeria", "formacion"}),
            vat_rate=s.vat_rate,
            irpf_rate=s.irpf_rate,
            kind="validated",
        )
        invoices.append(inv)
        return inv

    # 42 confirmadas, repartidas en los últimos 12 meses.
    for k in range(12):
        confirmed("alquiler", _month_day(today, k, 1), days_to_pay=5)
    for k in range(1, 12, 2):
        confirmed("telefonia", _month_day(today, k, 5))
    for k in range(1, 12, 2):
        confirmed("energia", _month_day(today, k, 12), days_to_pay=20)
    for k in (1, 4, 7, 10):
        confirmed("gestoria", _month_day(today, k, 2), days_to_pay=15)
    for key, months in [
        ("papeleria", (2, 5, 9)),
        ("informatica", (3, 8)),
        ("transportes", (6,)),
        ("catering", (4, 10)),
        ("publicidad", (2, 7)),
        ("seguros", (11,)),
        ("mantenimiento", (6,)),
    ]:
        for k in months:
            confirmed(key, _month_day(today, k, 8 + rng.randint(0, 15)))
    # Recientes y aún sin pagar: aparecen en «próximos vencimientos».
    confirmed("limpieza", today - timedelta(days=10))
    confirmed("transportes", today - timedelta(days=20))

    # Pagos: lo antiguo está pagado; quedan pendientes las recientes y dos vencidas.
    overdue = {id(i) for i in invoices if i.supplier.key in {"publicidad", "papeleria"}}
    overdue_kept: set[int] = set()
    for inv in sorted(invoices, key=lambda i: i.issue, reverse=True):
        age = (today - inv.issue).days
        is_overdue_example = (
            id(inv) in overdue and inv.due is not None and inv.due < today and 30 < age < 120
        )
        if is_overdue_example and len(overdue_kept) < 2:
            overdue_kept.add(id(inv))
            continue
        if age > 35 or (inv.supplier.key == "alquiler" and age > 5):  # el alquiler, al día
            inv.payment = "paid"
            inv.paid_at = min(inv.due or inv.issue, today)

    # 8 por revisar: pasan por el procesamiento real, con errores intencionados.
    def review(key: str, days_ago: int, lesson: str, **errors: object) -> DemoInvoice:
        s = by_key[key]
        issue = today - timedelta(days=days_ago)
        inv = DemoInvoice(
            supplier=s,
            number=number(s, issue),
            issue=issue,
            due=issue + timedelta(days=30),
            lines=lines(s, big=True),
            vat_rate=s.vat_rate,
            irpf_rate=None,
            kind="review",
            lesson=lesson,
            **errors,  # type: ignore[arg-type]
        )
        invoices.append(inv)
        return inv

    review("software", 2, "Sin errores: se confirma tal cual.")
    review("mensajeria", 4, "Sin errores: se confirma tal cual.")
    review(
        "formacion", 6, "El total impreso no cuadra con la base más el IVA.",
        printed_total_delta=D("10.00"),
    )  # fmt: skip
    bad_cif = by_key["papeleria"].tax_id[:-1] + (
        "A" if by_key["papeleria"].tax_id[-1] != "A" else "B"
    )
    review(
        "papeleria", 8, "CIF impreso no válido: se descarta y hay que completar el emisor a mano.",
        printed_tax_id=bad_cif,
    )  # fmt: skip
    review(
        "energia", 9, "El IBAN no es el que tenía el proveedor: posible fraude.",
        printed_iban=_iban(rng),
    )  # fmt: skip
    last_phone = max(
        (i for i in invoices if i.supplier.key == "telefonia" and i.kind == "validated"),
        key=lambda i: i.issue,
    )
    dup = review("telefonia", 11, "Mismo número que una factura ya confirmada: duplicada.")
    dup.number = last_phone.number
    counters["telefonia"] -= 1
    review("publicidad", 13, "Tipo de IVA poco habitual (18 %).").vat_rate = D(18)
    last_catering = max(
        (i for i in invoices if i.supplier.key == "catering" and i.kind == "validated"),
        key=lambda i: i.issue,
    )
    # Duplicado exacto: el mismo PDF (mismos datos) que una factura ya confirmada.
    invoices.append(
        replace(
            last_catering,
            kind="review",
            payment="pending",
            paid_at=None,
            copy_of=invoices.index(last_catering),
            lesson="El mismo documento ya se había subido y confirmado.",
        )
    )

    return DemoData(customer_tax_id, suppliers, invoices)
