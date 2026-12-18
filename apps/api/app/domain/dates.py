"""Fechas tal como aparecen en facturas españolas."""

import re
import unicodedata
from datetime import date, datetime
from zoneinfo import ZoneInfo

MONTHS = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
    "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11,
    "diciembre": 12, "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6, "jul": 7,
    "ago": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dic": 12,
}  # fmt: skip

_NUMERIC = re.compile(r"(?<!\d)(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4}|\d{2})(?!\d)")
_ISO = re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)")
_WORDS = re.compile(
    r"(?<!\d)(\d{1,2})\s*(?:de\s+)?([a-z]{3,10})\.?\s*(?:de\s+|del\s+)?(\d{4})(?!\d)"
)


MADRID = ZoneInfo("Europe/Madrid")


def local_today() -> date:
    """Fecha de hoy en España (península). El servidor puede estar en UTC."""
    return datetime.now(MADRID).date()


def _strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def _safe_date(year: int, month: int, day: int) -> date | None:
    if year < 100:
        year += 2000
    if not 1990 <= year <= 2100:
        return None
    try:
        return date(year, month, day)
    except ValueError:
        return None


def find_dates(line: str) -> list[tuple[date, str]]:
    """Fechas de una línea (día/mes/año, ISO o con el mes en letra), en orden."""
    text = _strip_accents(line.lower())
    found: list[tuple[int, date, str]] = []
    for m in _ISO.finditer(text):
        d = _safe_date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if d:
            found.append((m.start(), d, m.group(0)))
    for m in _NUMERIC.finditer(text):
        if any(start <= m.start() < start + len(raw) for start, _, raw in found):
            continue
        d = _safe_date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        if d:
            found.append((m.start(), d, m.group(0)))
    for m in _WORDS.finditer(text):
        month = MONTHS.get(m.group(2))
        if month is None:
            continue
        d = _safe_date(int(m.group(3)), month, int(m.group(1)))
        if d:
            found.append((m.start(), d, m.group(0)))
    found.sort(key=lambda item: item[0])
    return [(d, raw) for _, d, raw in found]
