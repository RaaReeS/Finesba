"""Extractor por reglas: expresiones regulares y heurísticas de maquetación.

Gratuito, local, determinista y explicable: cada valor sale de una línea
concreta del documento, que se guarda como evidencia. Funciona razonablemente
con facturas españolas de formato habitual; falla con maquetaciones atípicas,
y por eso la revisión humana es obligatoria.

Las búsquedas se hacen sobre el texto normalizado (minúsculas, sin tildes) y
la evidencia guardada es siempre la línea original.
"""

import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.domain.dates import find_dates
from app.domain.iban import is_valid_iban, normalize_iban
from app.domain.money import find_amounts, parse_percentage
from app.domain.tax_ids import normalize_tax_id, tax_id_kind
from app.extraction.schema import Evidence, ExtractionResult, InvoiceData, TaxKind, TaxLine
from app.pipeline.text import DocumentText

VERSION = "rules-1"


def _norm(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in decomposed if unicodedata.category(c) != "Mn")


@dataclass(frozen=True)
class Line:
    index: int
    page: int
    text: str  # original
    norm: str  # normalizado para las búsquedas

    @property
    def evidence(self) -> Evidence:
        return Evidence(page=self.page, text=self.text[:500])


# ---------------------------------------------------------------------------
# Patrones
# ---------------------------------------------------------------------------
_NUMBER_LABEL = re.compile(
    r"(?:n(?:\.|º|°|o|\?|\*|um\.?|umero)?\s*(?:de\s+)?factura"
    r"|factura\s*(?:n\s*[º°o.?*]|num(?:ero)?\.?|no\.?|#|nº)"
    r"|invoice\s*(?:no\.?|number|#)"
    r"|num(?:ero)?\.?\s+de\s+factura)"
    r"\s*[:.\-]?\s*"
)
_NUMBER_TOKEN = re.compile(r"([a-z0-9][a-z0-9\-/._]{0,40})", re.IGNORECASE)
_ISSUE_LABEL = re.compile(
    r"fecha\s*(?:de\s+)?(?:factura|emision|expedicion|documento)|fecha(?!\s*(?:de\s+)?(?:venc|pago|cobro|entrega|limite))|^date\b|invoice\s+date"
)
_DUE_LABEL = re.compile(
    r"venc(?:imiento|e)|fecha\s*(?:de\s+)?(?:pago|cobro|limite)|pagar\s+antes|due\s+date"
)
_TOTAL_STRONG = re.compile(
    r"total\s*(?:de\s+(?:la\s+)?)?(?:factura|a\s+pagar|importe|documento)|importe\s+total|total\s+eur|total\s*\(eur\)|total\s*€"
)
_TOTAL_WEAK = re.compile(r"^\s*total\b")
_NOT_TOTAL = re.compile(
    r"total\s+(?:iva|i\.v\.a|impuestos?|cuota|base|bruto|neto|lineas|unidades|retenc|irpf|igic|descuento)"
    r"|subtotal|base\s+imponible"
)
_SUBTOTAL = re.compile(
    r"base\s+imponible\s*(?:total)?|subtotal|total\s+base(?:\s+imponible)?|importe\s+neto|total\s+neto|suma\s+de\s+bases"
)
_TAX_TOTAL = re.compile(
    r"total\s+(?:iva|i\.v\.a\.?|impuestos|cuotas?)|cuota\s+(?:total\s+)?(?:de\s+)?iva|iva\s+total|total\s+igic"
)
_RATE = r"(\d{1,2}(?:[.,]\d{1,2})?)\s*%"
# "[il1]": el OCR confunde a menudo la I de "I.V.A." con l o 1.
_VAT = re.compile(r"\b([il1]\.?\s?v\.?\s?a\b\.?|igic)[^%\d]{0,25}" + _RATE)
_IRPF = re.compile(r"\b(irpf|retencion(?:\s+irpf)?)\b[^%\d]{0,25}(?:" + _RATE + r")?")
_RECARGO = re.compile(r"recargo\s+(?:de\s+)?equivalencia[^%\d]{0,15}" + _RATE)
_TAX_TABLE_HEADER = re.compile(r"base.*(?:%|tipo).*(?:cuota|importe)")
_PERCENT_NUMBER = re.compile(_RATE)
_TAX_ID = re.compile(
    r"(?<![a-z0-9])(?:es[\s\-]?)?"
    r"([abcdefghjnpqrsuvw][\s\-]?\d{7}[\s\-]?[0-9a-j]|\d{8}[\s\-]?[a-z]|[xyz][\s\-]?\d{7}[\s\-]?[a-z])"
    r"(?![a-z0-9])"
)
_IBAN = re.compile(r"\bes\d{2}(?:[\s\-]?\d{4}){5}\b")
_CUSTOMER_LABEL = re.compile(
    r"\b(?:cliente|facturar\s+a|datos\s+del\s+cliente|destinatario|adquirente|bill\s+to)\b"
)
_SUPPLIER_LABEL = re.compile(r"\b(?:emisor|proveedor|razon\s+social|vendedor)\b\s*:")
_LABEL_PREFIX = re.compile(
    r"^\s*(?:cliente|facturar\s+a|datos\s+del\s+cliente|destinatario|adquirente|emisor|proveedor|razon\s+social|nombre)\s*:?\s*",
    re.IGNORECASE,
)
_TAX_ID_LABEL = re.compile(r"\b(?:c\.?i\.?f\.?|n\.?i\.?f\.?|n\.?i\.?e\.?|dni|vat|nif-iva)\b\s*:?")
_NOT_A_NAME = re.compile(
    r"\d{5}|^c/|^calle\b|^avda|^avenida|^plaza|^pza|^paseo|^ctra|^pol\.|^tel\b|^telf|^telefono|^tfno|^email|@|www\.|https?:|"
    r"\bfactura\b|\bfecha\b|\bcliente\b|\btotal\b|\biban\b|\bpagina\b|\bcif\b|\bnif\b|"
    r"\bconcepto\b|\bcant\b|\bprecio\b|\bimporte\b|\bdescripcion\b|\bunidades\b|"
    r"\binvoice\b|\bdate\b|\bbill\b|\bvat\b"
)
# Palabras que inician otro dato en la misma línea (el OCR separa columnas con un solo espacio).
_NAME_STOP = re.compile(
    r"\s+(?=(?:n[uú]mero|fecha|factura|n[º°*?]|nif|cif|c\.i\.f|dni|vat|invoice|date|tel[eé]?f?|email)\b)",
    re.IGNORECASE,
)
_LEGAL_FORM = re.compile(
    r"\b(?:S\.?\s?L\.?(?:\s?U\.?|\s?L\.?|\s?N\.?E\.?)?|S\.?\s?A\.?(?:\s?U\.?)?|S\.?\s?COOP\.?|C\.?\s?B\.?|S\.?\s?C\.?)(?=\s|$|,)",
)
_LEADING_WORD = re.compile(r"^(?:factura(?:\s+simplificada)?|invoice)\s+", re.IGNORECASE)
_LABEL_VALUE_PREFIX = re.compile(r"^[^:]{1,25}:\s*\S+\s+")


class RulesExtractor:
    provider = "rules"
    model = VERSION

    def extract(self, document: DocumentText) -> ExtractionResult:
        lines = [
            Line(i, page, text, _norm(text))
            for i, (page, text) in enumerate(document.numbered_lines())
        ]
        data = InvoiceData()
        evidence: dict[str, Evidence] = {}

        def put(field: str, value: object, line: Line) -> None:
            if value is None:
                return
            setattr(data, field, value)
            evidence[field] = line.evidence

        put(*self._invoice_number(lines))
        put(*self._date("issue_date", lines, _ISSUE_LABEL, exclude=_DUE_LABEL))
        put(*self._date("due_date", lines, _DUE_LABEL))
        put(*self._labeled_amount("total", lines, self._total_lines(lines), last=True))
        put(
            *self._labeled_amount(
                "subtotal", lines, [ln for ln in lines if _SUBTOTAL.search(ln.norm)]
            )
        )
        self._taxes(lines, data, evidence)
        put(
            *self._labeled_amount(
                "tax_total", lines, [ln for ln in lines if _TAX_TOTAL.search(ln.norm)]
            )
        )
        if data.tax_total is None:
            charged = [(i, t) for i, t in enumerate(data.taxes) if t.kind != "irpf"]
            if len(charged) == 1 and charged[0][1].amount is not None:
                # Un único impuesto impreso: su cuota es el total de impuestos
                # (mismo dato, misma línea de evidencia).
                data.tax_total = charged[0][1].amount
                evidence["tax_total"] = evidence[f"taxes.{charged[0][0]}"]
        irpf = [(i, t) for i, t in enumerate(data.taxes) if t.kind == "irpf"]
        if len(irpf) == 1 and irpf[0][1].amount is not None:
            data.withholding_total = irpf[0][1].amount
            evidence["withholding_total"] = evidence[f"taxes.{irpf[0][0]}"]
        self._parties(lines, data, evidence)
        put(*self._iban(lines))
        currency_line = next(
            (ln for ln in lines if "€" in ln.text or re.search(r"\beur\b", ln.norm)), None
        )
        if currency_line is not None:
            put("currency", "EUR", currency_line)

        return ExtractionResult(data=data, evidence=evidence, provider="rules", model=VERSION)

    # -- número y fechas ----------------------------------------------------
    @staticmethod
    def _invoice_number(lines: list[Line]) -> tuple[str, str | None, Line]:
        for line in lines:
            match = _NUMBER_LABEL.search(line.norm)
            if not match:
                continue
            rest = (
                line.text[match.end() :]
                if len(line.text) == len(line.norm)
                else line.norm[match.end() :]
            )
            token = _NUMBER_TOKEN.match(rest.strip())
            candidates = [token.group(1)] if token else []
            # Etiqueta en una línea y número en la siguiente (diseño en tabla).
            if not candidates and line.index + 1 < len(lines):
                nxt = _NUMBER_TOKEN.match(lines[line.index + 1].text.strip())
                if nxt:
                    candidates.append(nxt.group(1))
                    line = lines[line.index + 1]
            for candidate in candidates:
                candidate = candidate.rstrip(".,:;")
                if any(ch.isdigit() for ch in candidate) and not find_dates(candidate):
                    return "invoice_number", candidate.upper(), line
        return "invoice_number", None, lines[0] if lines else Line(0, 1, "-", "-")

    @staticmethod
    def _date(
        field: str,
        lines: list[Line],
        label: re.Pattern[str],
        exclude: re.Pattern[str] | None = None,
    ) -> tuple[str, date | None, Line]:
        for line in lines:
            match = label.search(line.norm)
            if not match or (exclude is not None and exclude.search(line.norm)):
                continue
            after = line.text[match.start() :]
            dates = find_dates(after)
            if dates:
                return field, dates[0][0], line
            if line.index + 1 < len(lines):
                nxt = lines[line.index + 1]
                dates = find_dates(nxt.text)
                if dates:
                    return field, dates[0][0], nxt
        if field == "issue_date":
            # Si en todo el documento solo aparece una fecha, es la de emisión.
            dated = [(ln, find_dates(ln.text)) for ln in lines]
            dated = [(ln, d) for ln, d in dated if d]
            if len(dated) == 1 and len(dated[0][1]) == 1:
                return field, dated[0][1][0][0], dated[0][0]
        return field, None, lines[0] if lines else Line(0, 1, "-", "-")

    # -- importes -------------------------------------------------------------
    @staticmethod
    def _total_lines(lines: list[Line]) -> list[Line]:
        strong = [
            ln for ln in lines if _TOTAL_STRONG.search(ln.norm) and not _NOT_TOTAL.search(ln.norm)
        ]
        if strong:
            return strong
        return [
            ln for ln in lines if _TOTAL_WEAK.search(ln.norm) and not _NOT_TOTAL.search(ln.norm)
        ]

    @staticmethod
    def _labeled_amount(
        field: str, lines: list[Line], candidates: list[Line], *, last: bool = False
    ) -> tuple[str, Decimal | None, Line]:
        ordered = list(reversed(candidates)) if last else candidates
        for line in ordered:
            amounts = find_amounts(line.text)
            if amounts:
                return field, abs(amounts[-1][0]), line
            # Etiqueta sola y el importe en la línea siguiente.
            if line.index + 1 < len(lines):
                nxt = lines[line.index + 1]
                nxt_amounts = find_amounts(nxt.text)
                if len(nxt_amounts) == 1 and not re.search(r"[a-z]{4,}", nxt.norm):
                    return field, abs(nxt_amounts[0][0]), nxt
        return field, None, lines[0] if lines else Line(0, 1, "-", "-")

    @staticmethod
    def _taxes(lines: list[Line], data: InvoiceData, evidence: dict[str, Evidence]) -> None:
        def add(
            kind: TaxKind,
            rate: Decimal | None,
            base: Decimal | None,
            amount: Decimal | None,
            line: Line,
        ) -> None:
            if amount is None and base is None:
                return
            key = (kind, rate, base, amount)
            if any((t.kind, t.rate, t.base, t.amount) == key for t in data.taxes):
                return
            evidence[f"taxes.{len(data.taxes)}"] = line.evidence
            data.taxes.append(TaxLine(kind=kind, rate=rate, base=base, amount=amount))

        table_mode = False
        for line in lines:
            norm = line.norm
            if _TAX_TABLE_HEADER.search(norm) and not find_amounts(line.text):
                table_mode = True
                continue
            if table_mode:
                # Fila de tabla "base  tipo%  cuota" (el % puede faltar en tablas).
                amounts = [a for a, _ in find_amounts(line.text)]
                rate_match = _PERCENT_NUMBER.search(norm)
                if len(amounts) >= 2 and not re.search(r"[a-z]{3,}", norm.replace("iva", "")):
                    rate = parse_percentage(rate_match.group(1)) if rate_match else None
                    if rate is None and len(amounts) == 3:
                        rate, amounts = (
                            amounts[1].quantize(Decimal("0.01")),
                            [amounts[0], amounts[2]],
                        )
                    if rate is not None and Decimal(0) <= rate <= Decimal(30):
                        add("iva", rate, abs(amounts[0]), abs(amounts[-1]), line)
                        continue
                table_mode = False
            if _TAX_TOTAL.search(norm) or (_SUBTOTAL.search(norm) and not _VAT.search(norm)):
                continue
            for pattern, kind in (
                (_RECARGO, "recargo_equivalencia"),
                (_VAT, None),
                (_IRPF, "irpf"),
            ):
                match = pattern.search(norm)
                if not match:
                    continue
                if kind is None:
                    tax_kind: TaxKind = "igic" if "igic" in match.group(1) else "iva"
                    rate_text = match.group(2)
                elif kind == "irpf":
                    tax_kind = "irpf"
                    rate_text = match.group(2)
                else:
                    tax_kind = "recargo_equivalencia"
                    rate_text = match.group(1)
                rate = parse_percentage(rate_text) if rate_text else None
                amounts = [
                    abs(a)
                    for a, _ in find_amounts(
                        line.text[match.end() :] if len(line.text) == len(norm) else line.text
                    )
                ]
                if not amounts:
                    break
                base = amounts[0] if len(amounts) >= 2 else None
                add(tax_kind, rate, base, amounts[-1], line)
                break

    # -- partes ---------------------------------------------------------------
    @staticmethod
    def _parties(lines: list[Line], data: InvoiceData, evidence: dict[str, Evidence]) -> None:
        found: list[tuple[Line, str]] = []
        for line in lines:
            for match in _TAX_ID.finditer(line.norm):
                value = normalize_tax_id(match.group(1))
                if not any(v == value for _, v in found):
                    found.append((line, value))
        # Preferir identificadores con carácter de control correcto (el OCR puede corromper otros).
        valid = [item for item in found if tax_id_kind(item[1]) is not None] or found

        label = next(
            ((ln, m) for ln in lines if (m := _CUSTOMER_LABEL.search(ln.norm)) is not None), None
        )
        customer_start = label[0].index if label else None

        def in_customer_block(line: Line) -> bool:
            return customer_start is not None and 0 <= line.index - customer_start <= 4

        customer = next((item for item in valid if in_customer_block(item[0])), None)
        supplier = next((item for item in valid if item is not customer), None)

        if customer is not None:
            data.customer_tax_id, evidence["customer_tax_id"] = customer[1], customer[0].evidence
        if label is not None:
            found_name = _customer_name(lines, label[0], label[1].end())
            if found_name is not None:
                data.customer_name, evidence["customer_name"] = (
                    found_name[0],
                    found_name[1].evidence,
                )
        if supplier is not None:
            data.supplier_tax_id, evidence["supplier_tax_id"] = supplier[1], supplier[0].evidence
            name = _supplier_name(lines, supplier[0], customer_start)
            if name is not None:
                data.supplier_name, evidence["supplier_name"] = name[0], name[1].evidence
        if data.supplier_name is None:
            labeled = next((ln for ln in lines if _SUPPLIER_LABEL.search(ln.norm)), None)
            if labeled is not None:
                name_text = _clean_name(_LABEL_PREFIX.sub("", labeled.text))
                if name_text and _looks_like_name(name_text):
                    data.supplier_name, evidence["supplier_name"] = name_text, labeled.evidence

    @staticmethod
    def _iban(lines: list[Line]) -> tuple[str, str | None, Line]:
        for line in lines:
            for match in _IBAN.finditer(line.norm):
                value = normalize_iban(match.group(0))
                if is_valid_iban(value):
                    return "supplier_iban", value, line
        return "supplier_iban", None, lines[0] if lines else Line(0, 1, "-", "-")


def _segments(text: str) -> list[str]:
    """Columnas de una línea visual (separadas por dos o más espacios)."""
    return [seg.strip() for seg in re.split(r"\s{2,}", text) if seg.strip()]


def _looks_like_name(text: str) -> bool:
    norm = _norm(text)
    return (
        len(re.findall(r"[a-z]", norm)) >= 3
        and not _NOT_A_NAME.search(norm)
        and not _TAX_ID.search(norm)
        and not find_amounts(text)
        and not find_dates(text)
        and not _NUMBER_LABEL.search(norm)
    )


def _supplier_name(
    lines: list[Line], id_line: Line, customer_start: int | None
) -> tuple[str, Line] | None:
    """Nombre del emisor: en la misma línea que su NIF, o la primera línea de su bloque."""
    label = _TAX_ID_LABEL.search(id_line.norm)
    if label and label.start() > 3:
        before = _clean_name(
            _segments(id_line.text[: label.start()])[-1]
            if _segments(id_line.text[: label.start()])
            else ""
        )
        if before and _looks_like_name(before):
            return before, id_line
    # El nombre suele encabezar el bloque del emisor: el segmento válido más alto
    # en las líneas anteriores al NIF (sin entrar en el bloque del cliente).
    window = [
        ln
        for ln in lines[max(0, id_line.index - 6) : id_line.index]
        if customer_start is None or not 0 <= ln.index - customer_start <= 4
    ]
    candidates = [
        (name, ln)
        for ln in window
        for segment in _segments(_LABEL_PREFIX.sub("", ln.text))
        if (name := _clean_name(segment)) and _looks_like_name(name)
    ]
    # Una forma jurídica (S.L., S.A.…) es la mejor señal; si no hay (autónomos),
    # el primer candidato: el nombre suele encabezar el bloque del emisor.
    return next((c for c in candidates if _LEGAL_FORM.search(c[0])), None) or next(
        iter(candidates), None
    )


def _customer_name(lines: list[Line], label_line: Line, label_end: int) -> tuple[str, Line] | None:
    """Nombre del cliente: tras la etiqueta, en la columna siguiente o debajo (misma columna)."""
    text = label_line.text
    segments = _segments(text)
    # Segmento que contiene la etiqueta (por posición de carácter).
    offset, column = 0, 0
    for i, seg in enumerate(segments):
        pos = text.find(seg, offset)
        if pos <= label_end <= pos + len(seg):
            column = i
            remainder = _clean_name(text[label_end : pos + len(seg)].strip(" :"))
            if remainder and _looks_like_name(remainder):
                return remainder, label_line
            if i + 1 < len(segments) and _looks_like_name(segments[i + 1]):
                return segments[i + 1], label_line
            break
        offset = pos + len(seg)
    for ln in lines[label_line.index + 1 : label_line.index + 4]:
        segs = _segments(ln.text)
        candidates = [segs[column]] if column < len(segs) else []
        if len(segs) == 1:
            candidates = segs
        for seg in candidates:
            for variant in (seg, _LABEL_VALUE_PREFIX.sub("", seg)):
                name = _clean_name(_LABEL_PREFIX.sub("", variant))
                if name and _looks_like_name(name):
                    return name, ln
    return None


def _clean_name(text: str) -> str | None:
    text = re.sub(r"\s{2,}.*$", "", text.strip())  # corta columnas a la derecha
    text = _NAME_STOP.split(text, maxsplit=1)[0]
    text = _LEADING_WORD.sub("", text)
    text = text.strip(" :-·|,")
    if not text or len(text) > 200:
        return None
    return text
