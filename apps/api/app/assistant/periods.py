"""Periodos de fechas en lenguaje natural («este mes», «en octubre»…), deterministas."""

import calendar
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

MONTHS = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
    "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)  # fmt: skip

PeriodKind = Literal[
    "today",
    "this_week",
    "next_week",
    "this_month",
    "last_month",
    "this_quarter",
    "this_year",
    "last_year",
    "last_30_days",
    "month",
    "year",
    "custom",
]
MAX_DAYS = 366 * 5


@dataclass(frozen=True)
class Period:
    start: date
    end: date
    label: str  # «diciembre de 2026», «esta semana (del 14 al 20 de diciembre)»

    def contains(self, day: date) -> bool:
        return self.start <= day <= self.end


def normalize(text: str) -> str:
    """Minúsculas, sin tildes y con espacios simples."""
    decomposed = unicodedata.normalize("NFD", text.lower())
    plain = "".join(c for c in decomposed if unicodedata.category(c) != "Mn")
    return " ".join(plain.split())


def _es(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def month_period(year: int, month: int) -> Period:
    last = calendar.monthrange(year, month)[1]
    return Period(date(year, month, 1), date(year, month, last), f"{MONTHS[month - 1]} de {year}")


def year_period(year: int) -> Period:
    return Period(date(year, 1, 1), date(year, 12, 31), str(year))


def custom_period(start: date, end: date) -> Period | None:
    if start > end or (end - start).days > MAX_DAYS:
        return None
    return Period(start, end, f"del {_es(start)} al {_es(end)}")


def _week(monday: date, label: str) -> Period:
    sunday = monday + timedelta(days=6)
    return Period(
        monday,
        sunday,
        f"{label} (del {monday.day} de {MONTHS[monday.month - 1]} "
        f"al {sunday.day} de {MONTHS[sunday.month - 1]})",
    )


def named_period(kind: PeriodKind, today: date) -> Period | None:
    """Periodo relativo a hoy. `month`, `year` y `custom` necesitan datos aparte."""
    if kind == "today":
        return Period(today, today, f"hoy ({_es(today)})")
    if kind == "this_week":
        return _week(today - timedelta(days=today.weekday()), "esta semana")
    if kind == "next_week":
        return _week(
            today - timedelta(days=today.weekday()) + timedelta(days=7), "la semana que viene"
        )
    if kind == "this_month":
        return month_period(today.year, today.month)
    if kind == "last_month":
        previous = today.replace(day=1) - timedelta(days=1)
        return month_period(previous.year, previous.month)
    if kind == "this_quarter":
        first = 3 * ((today.month - 1) // 3) + 1
        last = calendar.monthrange(today.year, first + 2)[1]
        quarter = (first - 1) // 3 + 1
        return Period(
            date(today.year, first, 1), date(today.year, first + 2, last),
            f"el {quarter}.º trimestre de {today.year}",
        )  # fmt: skip
    if kind == "this_year":
        return year_period(today.year)
    if kind == "last_year":
        return year_period(today.year - 1)
    if kind == "last_30_days":
        start = today - timedelta(days=29)
        return Period(start, today, f"los últimos 30 días (del {_es(start)} al {_es(today)})")
    return None


_MONTH_RE = re.compile(r"\b(" + "|".join(MONTHS) + r"|setiembre)\b(?:\s+(?:de|del)?\s*(\d{4}))?")
_YEAR_RE = re.compile(r"\b(?:en|del|de|ano)\s+(20\d{2})\b")
_LAST_DAYS_RE = re.compile(r"\bultimos?\s+(\d{1,3})\s+dias\b")


def parse_period(question: str, today: date) -> Period | None:
    """Periodo mencionado en la pregunta, o None si no menciona ninguno."""
    q = normalize(question)
    if re.search(r"\b(semana que viene|proxima semana|siguiente semana)\b", q):
        return named_period("next_week", today)
    if re.search(r"\b(esta semana|semana actual)\b", q):
        return named_period("this_week", today)
    if re.search(r"\bhoy\b", q):
        return named_period("today", today)
    if re.search(r"\b(mes pasado|mes anterior|ultimo mes)\b", q):
        return named_period("last_month", today)
    if re.search(r"\b(este mes|mes actual|en el mes)\b", q):
        return named_period("this_month", today)
    if re.search(r"\b(este trimestre|trimestre actual)\b", q):
        return named_period("this_quarter", today)
    if re.search(r"\b(ano pasado|ano anterior)\b", q):
        return named_period("last_year", today)
    if re.search(r"\b(este ano|ano actual|en lo que va de ano)\b", q):
        return named_period("this_year", today)
    if match := _LAST_DAYS_RE.search(q):
        days = int(match.group(1))
        if 1 <= days <= 366:
            start = today - timedelta(days=days - 1)
            return Period(start, today, f"los últimos {days} días")
    if match := _MONTH_RE.search(q):
        name = "septiembre" if match.group(1) == "setiembre" else match.group(1)
        month = MONTHS.index(name) + 1
        # Sin año: el último mes con ese nombre que ya ha empezado.
        year = int(match.group(2)) if match.group(2) else (
            today.year if month <= today.month else today.year - 1
        )  # fmt: skip
        return month_period(year, month)
    if match := _YEAR_RE.search(q):
        return year_period(int(match.group(1)))
    return None
