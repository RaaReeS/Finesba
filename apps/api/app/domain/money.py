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


_USER_THOUSANDS_DOT = re.compile(r"^\d{1,3}(\.\d{3})+$")
_USER_THOUSANDS_COMMA = re.compile(r"^\d{1,3}(,\d{3})+$")


def parse_user_amount(raw: str) -> Decimal:
    """Importe escrito por una persona en un formulario. Más estricto que `parse_amount`.

    Admite "1234,56", "1.234,56", "1234.56", "1,234.56", "-12,5" y "1.234" (miles).
    Rechaza (ValueError) lo ambiguo o con más de dos decimales: nunca redondea en silencio.
    """
    text = raw.strip().replace("€", "").replace("EUR", "").replace(" ", "").replace(" ", "")
    negative = text.startswith("-")
    text = text.removeprefix("-")
    if not text or not re.fullmatch(r"[\d.,]+", text):
        raise ValueError("No es un importe válido.")
    if "," in text and "." in text:
        decimal_sep = "," if text.rfind(",") > text.rfind(".") else "."
        integer, decimals = text.rsplit(decimal_sep, 1)
        thousands = "." if decimal_sep == "," else ","
        if not re.fullmatch(r"\d{1,3}(" + re.escape(thousands) + r"\d{3})*", integer):
            raise ValueError("Separadores de miles mal colocados.")
        integer = integer.replace(thousands, "")
    elif "," in text:
        if _USER_THOUSANDS_COMMA.match(text) and text.count(",") > 1:
            integer, decimals = text.replace(",", ""), ""
        else:
            integer, _, decimals = text.rpartition(",")
    elif "." in text:
        if _USER_THOUSANDS_DOT.match(text):
            integer, decimals = text.replace(".", ""), ""
        else:
            integer, _, decimals = text.rpartition(".")
    else:
        integer, decimals = text, ""
    if not integer.isdigit() or (decimals and not decimals.isdigit()):
        raise ValueError("No es un importe válido.")
    if len(decimals) > 2:
        raise ValueError("Como máximo dos decimales.")
    value = Decimal(f"{integer}.{decimals or '0'}")
    if value >= Decimal("1e12"):
        raise ValueError("El importe es demasiado grande.")
    return round_money(-value if negative else value)


def format_money(value: Decimal | None, currency: str = "EUR") -> str:
    """Importe en formato español: «1.234,56 €» (otras monedas: «50,00 USD»)."""
    if value is None:
        return "—"
    sign = "-" if value < 0 else ""
    integer, decimals = f"{abs(value):.2f}".split(".")
    groups = f"{int(integer):,}".replace(",", ".")
    symbol = "€" if currency == "EUR" else currency
    return f"{sign}{groups},{decimals} {symbol}"
