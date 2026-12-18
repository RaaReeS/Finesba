"""Comprobaciones deterministas de una factura (sin IA, con Decimal).

Las alertas señalan **posibles incidencias** para que una persona decida; nunca
afirman que haya fraude ni un error seguro. Gravedad:

- `error`: impide confirmar (falta un dato imprescindible o un valor imposible).
- `warning`: hay que revisarla y reconocerla explícitamente antes de confirmar.
- `info`: dato útil, no bloquea.

Cuando la comprobación permite calcular el valor esperado, se incluye en
`details` (como texto decimal) para que la interfaz pueda ofrecerlo.
"""

import dataclasses
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Literal

from app.domain.iban import is_valid_iban, normalize_iban
from app.domain.money import CENT, round_money
from app.domain.tax_ids import normalize_tax_id, tax_id_kind

Severity = Literal["info", "warning", "error"]

# Diferencia máxima aceptada por redondeos (un céntimo).
TOLERANCE = CENT
# Tipos de IVA vigentes en España (general, reducido, superreducido, 0 % y 5 % temporal).
SPANISH_VAT_RATES = {Decimal(r) for r in ("0", "4", "5", "10", "21")}
RECARGO_RATES = {Decimal(r) for r in ("0", "0.5", "0.62", "1", "1.4", "1.75", "5.2")}


@dataclass(frozen=True)
class Alert:
    code: str
    severity: Severity
    message: str
    field: str | None = None
    details: dict[str, Any] = dataclasses.field(default_factory=dict)


@dataclass(frozen=True)
class TaxValues:
    kind: str
    rate: Decimal | None
    base: Decimal | None
    amount: Decimal | None


@dataclass(frozen=True)
class InvoiceValues:
    invoice_number: str | None = None
    issue_date: date | None = None
    due_date: date | None = None
    supplier_name: str | None = None
    supplier_tax_id: str | None = None
    supplier_iban: str | None = None
    customer_name: str | None = None
    customer_tax_id: str | None = None
    currency: str = "EUR"
    subtotal: Decimal | None = None
    tax_total: Decimal | None = None
    withholding_total: Decimal | None = None
    total: Decimal | None = None
    taxes: tuple[TaxValues, ...] = ()


@dataclass(frozen=True)
class DuplicateCandidate:
    invoice_id: str
    status: str
    issue_date: date | None


@dataclass(frozen=True)
class ValidationContext:
    """Datos externos que necesitan algunas comprobaciones (los aporta el servicio)."""

    today: date
    duplicates: tuple[DuplicateCandidate, ...] = ()
    known_supplier_iban: str | None = None  # IBAN registrado para el proveedor, si existe


def _money(value: Decimal) -> str:
    return f"{round_money(value):.2f}"


def _differs(a: Decimal, b: Decimal) -> bool:
    return abs(a - b) > TOLERANCE


def validate_invoice(values: InvoiceValues, ctx: ValidationContext) -> list[Alert]:
    alerts: list[Alert] = []
    alerts += _required(values)
    alerts += _identifiers(values)
    alerts += _dates(values, ctx)
    alerts += _amounts(values)
    alerts += _taxes(values)
    alerts += _context(values, ctx)
    return alerts


def _required(v: InvoiceValues) -> list[Alert]:
    out = []
    if not v.supplier_name:
        out.append(
            Alert("missing_supplier", "error", "Falta el nombre del proveedor.", "supplier_name")
        )
    if v.issue_date is None:
        out.append(Alert("missing_issue_date", "error", "Falta la fecha de emisión.", "issue_date"))
    if v.total is None:
        out.append(Alert("missing_total", "error", "Falta el total de la factura.", "total"))
    if not v.invoice_number:
        out.append(
            Alert(
                "missing_invoice_number",
                "warning",
                "No hay número de factura. Todas las facturas deben tenerlo; sin él no se "
                "pueden detectar duplicados.",
                "invoice_number",
            )
        )
    return out


def _identifiers(v: InvoiceValues) -> list[Alert]:
    out = []
    if not v.supplier_tax_id:
        out.append(
            Alert(
                "missing_supplier_tax_id",
                "warning",
                "No hay NIF/CIF del proveedor. Es necesario para deducir el IVA.",
                "supplier_tax_id",
            )
        )
    elif tax_id_kind(normalize_tax_id(v.supplier_tax_id)) is None:
        out.append(
            Alert(
                "invalid_supplier_tax_id",
                "warning",
                "El NIF/CIF del proveedor no tiene un formato español válido o su carácter de "
                "control no cuadra. Puede ser un error de lectura o un identificador extranjero.",
                "supplier_tax_id",
            )
        )
    if v.customer_tax_id and tax_id_kind(normalize_tax_id(v.customer_tax_id)) is None:
        out.append(
            Alert(
                "invalid_customer_tax_id",
                "warning",
                "El NIF/CIF del cliente no tiene un formato español válido.",
                "customer_tax_id",
            )
        )
    if v.supplier_iban and not is_valid_iban(v.supplier_iban):
        out.append(
            Alert(
                "invalid_iban",
                "warning",
                "El IBAN no es válido (sus dígitos de control no cuadran).",
                "supplier_iban",
            )
        )
    return out


def _dates(v: InvoiceValues, ctx: ValidationContext) -> list[Alert]:
    out = []
    if v.issue_date and v.issue_date > ctx.today:
        out.append(
            Alert(
                "issue_date_in_future",
                "warning",
                "La fecha de emisión es posterior a hoy.",
                "issue_date",
            )
        )
    if v.issue_date and v.due_date and v.due_date < v.issue_date:
        out.append(
            Alert(
                "due_before_issue",
                "warning",
                "El vencimiento es anterior a la fecha de emisión.",
                "due_date",
            )
        )
    elif v.due_date and v.due_date < ctx.today:
        out.append(
            Alert(
                "due_date_passed",
                "info",
                "La fecha de vencimiento ya ha pasado.",
                "due_date",
            )
        )
    return out


def _amounts(v: InvoiceValues) -> list[Alert]:
    out = []
    if v.total is not None and v.total < 0:
        out.append(
            Alert(
                "negative_total",
                "info",
                "El total es negativo: suele tratarse de una factura rectificativa o un abono.",
                "total",
            )
        )
    if v.withholding_total is not None and v.withholding_total < 0:
        out.append(
            Alert(
                "negative_withholding",
                "error",
                "La retención se indica en positivo; se resta del total automáticamente.",
                "withholding_total",
            )
        )
    if v.subtotal is not None and v.total is not None:
        expected = v.subtotal + (v.tax_total or Decimal(0)) - (v.withholding_total or Decimal(0))
        if _differs(expected, v.total):
            out.append(
                Alert(
                    "totals_mismatch",
                    "warning",
                    "Base + impuestos − retención no coincide con el total.",
                    "total",
                    {"expected": _money(expected), "actual": _money(v.total)},
                )
            )
    if v.currency != "EUR":
        out.append(
            Alert(
                "foreign_currency",
                "info",
                f"La factura está en {v.currency}. Los importes se guardan sin convertir a euros.",
                "currency",
            )
        )
    return out


def _taxes(v: InvoiceValues) -> list[Alert]:
    out = []
    for index, tax in enumerate(v.taxes):
        missing = [name for name in ("rate", "base", "amount") if getattr(tax, name) is None]
        if missing:
            details: dict[str, Any] = {"index": index, "missing": missing}
            same_kind = [t for t in v.taxes if t.kind == tax.kind]
            # Con una sola línea de ese impuesto, su base suele ser la base imponible:
            # se ofrece como sugerencia, nunca se rellena sola.
            if "base" in missing and len(same_kind) == 1 and v.subtotal is not None:
                details["suggested_base"] = _money(v.subtotal)
            out.append(
                Alert(
                    "incomplete_tax_line",
                    "error",
                    f"Completa el tipo, la base y la cuota de la línea de impuesto {index + 1}.",
                    f"taxes.{index}.{missing[0]}",
                    details,
                )
            )
        if tax.rate is not None and tax.base is not None and tax.amount is not None:
            expected = round_money(tax.base * tax.rate / 100)
            if _differs(expected, tax.amount):
                out.append(
                    Alert(
                        "tax_line_mismatch",
                        "warning",
                        f"La cuota de la línea {index + 1} no corresponde a su base y tipo.",
                        f"taxes.{index}.amount",
                        {
                            "index": index,
                            "expected": _money(expected),
                            "actual": _money(tax.amount),
                        },
                    )
                )
        if tax.kind == "iva" and tax.rate is not None and tax.rate not in SPANISH_VAT_RATES:
            out.append(
                Alert(
                    "unusual_vat_rate",
                    "info",
                    f"Un IVA del {tax.rate.normalize():f} % no es un tipo habitual en España.",
                    f"taxes.{index}.rate",
                )
            )
        if (
            tax.kind == "recargo_equivalencia"
            and tax.rate is not None
            and tax.rate not in RECARGO_RATES
        ):
            out.append(
                Alert(
                    "unusual_recargo_rate",
                    "info",
                    "El tipo de recargo de equivalencia no es uno de los habituales.",
                    f"taxes.{index}.rate",
                )
            )
        if tax.amount is not None and tax.amount < 0 and tax.kind == "irpf":
            out.append(
                Alert(
                    "negative_irpf_line",
                    "error",
                    "La cuota de IRPF se indica en positivo.",
                    f"taxes.{index}.amount",
                )
            )

    charged = [t for t in v.taxes if t.kind != "irpf"]
    withheld = [t for t in v.taxes if t.kind == "irpf"]
    if charged and v.tax_total is not None and all(t.amount is not None for t in charged):
        expected = sum((t.amount for t in charged if t.amount is not None), Decimal(0))
        if _differs(expected, v.tax_total):
            out.append(
                Alert(
                    "tax_total_mismatch",
                    "warning",
                    "La suma de las líneas de impuestos no coincide con el total de impuestos.",
                    "tax_total",
                    {"expected": _money(expected), "actual": _money(v.tax_total)},
                )
            )
    if withheld and v.withholding_total is not None and all(t.amount is not None for t in withheld):
        expected = sum((t.amount for t in withheld if t.amount is not None), Decimal(0))
        if _differs(expected, v.withholding_total):
            out.append(
                Alert(
                    "withholding_mismatch",
                    "warning",
                    "La suma de las líneas de IRPF no coincide con la retención.",
                    "withholding_total",
                    {"expected": _money(expected), "actual": _money(v.withholding_total)},
                )
            )
    # Las bases de los impuestos repercutidos deben sumar la base imponible.
    vat = [t for t in charged if t.kind in ("iva", "igic")]
    if vat and v.subtotal is not None and all(t.base is not None for t in vat):
        expected = sum((t.base for t in vat if t.base is not None), Decimal(0))
        if _differs(expected, v.subtotal):
            out.append(
                Alert(
                    "bases_mismatch",
                    "warning",
                    "La suma de las bases por tipo de IVA no coincide con la base imponible.",
                    "subtotal",
                    {"expected": _money(expected), "actual": _money(v.subtotal)},
                )
            )
    return out


def _context(v: InvoiceValues, ctx: ValidationContext) -> list[Alert]:
    out = []
    if ctx.duplicates:
        first = ctx.duplicates[0]
        out.append(
            Alert(
                "possible_duplicate",
                "warning",
                "Ya hay otra factura de este proveedor con el mismo número. Comprueba que no "
                "la estés registrando dos veces.",
                "invoice_number",
                {
                    "invoice_id": first.invoice_id,
                    "status": first.status,
                    "count": len(ctx.duplicates),
                },
            )
        )
    if (
        v.supplier_iban
        and ctx.known_supplier_iban
        and normalize_iban(v.supplier_iban) != normalize_iban(ctx.known_supplier_iban)
    ):
        out.append(
            Alert(
                "iban_changed",
                "warning",
                "El IBAN no coincide con el que tienes registrado para este proveedor. Antes de "
                "pagar, confírmalo con el proveedor por un canal que ya conozcas (no por los "
                "datos de esta factura).",
                "supplier_iban",
                {"known_iban_last4": normalize_iban(ctx.known_supplier_iban)[-4:]},
            )
        )
    return out


def blocking(alerts: list[Alert]) -> list[Alert]:
    return [a for a in alerts if a.severity == "error"]


def needs_acknowledgement(alerts: list[Alert]) -> list[Alert]:
    return [a for a in alerts if a.severity == "warning"]
