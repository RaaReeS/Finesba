"""Importes: lectura de cantidades escritas en facturas, siempre con Decimal.

`float` no sirve para dinero (0,1 + 0,2 = 0,30000000000000004). Todos los
importes se representan con Decimal y dos decimales.
"""

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CENT = Decimal("0.01")

# Cantidades con decimales (1.234,56 · 1234,56 · 1,234.56 · 120.00) o enteras
# seguidas de símbolo de moneda (145 €). Los decimales son obligatorios en el
# primer caso para no confundir importes con referencias, cantidades o años.
AMOUNT_PATTERN = re.compile(
    r"(?<![\w.,])-?\s?"
    r"(?:\d{1,3}(?:[.\s]\d{3})+,\d{2}"  # 1.234,56 / 1 234,56
    r"|\d{1,3}(?:,\d{3})+\.\d{2}"  # 1,234.56
    r"|\d+[.,]\d{2}"  # 1234,56 / 1234.56
    r"|\d+(?=\s?(?:€|EUR\b)))"  # 145 €
    r"(?![\d%])(?!\s?%)"
)


def round_money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def parse_amount(raw: str) -> Decimal | None:
    """Convierte un importe escrito ('1.234,56 €', '-150,00') en Decimal, o None."""
    text = raw.strip().replace("€", "").replace("EUR", "").replace(" ", " ").strip()
    negative = text.startswith("-")
    text = text.lstrip("-").strip().replace(" ", "")
    if not text:
        return None
    if "," in text and "." in text:
        decimal_sep = "," if text.rfind(",") > text.rfind(".") else "."
    elif "," in text:
        decimal_sep = "," if len(text) - text.rfind(",") - 1 == 2 else ""
    elif "." in text:
        decimal_sep = "." if len(text) - text.rfind(".") - 1 == 2 else ""
    else:
        decimal_sep = ""
    thousands = {",", "."} - {decimal_sep}
    for sep in thousands:
        text = text.replace(sep, "")
    if decimal_sep:
        text = text.replace(decimal_sep, ".")
    try:
        value = Decimal(text)
    except InvalidOperation:
        return None
    return round_money(-value if negative else value)


def find_amounts(line: str) -> list[tuple[Decimal, str]]:
    """Importes de una línea, en orden, con el texto original de cada uno."""
    found: list[tuple[Decimal, str]] = []
    for match in AMOUNT_PATTERN.finditer(line):
        value = parse_amount(match.group(0))
        if value is not None:
            found.append((value, match.group(0).strip()))
    return found


def parse_percentage(raw: str) -> Decimal | None:
    try:
        return Decimal(raw.replace(",", ".").strip()).quantize(CENT)
    except InvalidOperation:
        return None
