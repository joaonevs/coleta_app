"""Extração determinística de números e períodos citados numa afirmação (formato brasileiro)."""
import re
from datetime import date
from app.collectors.normalize import fold
from app.verification import deterministic

_NUM = r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?"
_PCT = re.compile(rf"({_NUM})\s?(?:%|por\s+cento)", re.I)
_PLAIN = re.compile(rf"(?<![\w.,/])({_NUM})(?![\w/]|[.,]\d)")
_MONTHS = {m: i + 1 for i, m in enumerate(["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho",
                                           "agosto", "setembro", "outubro", "novembro", "dezembro"])}
_MONTH_YEAR = re.compile(r"\b(" + "|".join(_MONTHS) + r")\s+(?:de\s+)?(\d{4})\b")
_NUM_MONTH_YEAR = re.compile(r"(?<![\d/])(0?[1-9]|1[0-2])/(\d{4})\b")
_YEAR = re.compile(r"\b(?:em|no\s+ano\s+de|durante|ao\s+longo\s+de|de)\s+((?:19|20)\d{2})\b")


def parse_ptbr(s: str) -> float:
    return float(s.replace(".", "").replace(",", "."))


def extract_percentages(text: str) -> list[float]:
    return [parse_ptbr(m.group(1)) for m in _PCT.finditer(text or "")]


def extract_numbers(text: str) -> list[float]:
    """Números soltos (ex.: 7.695,82). Exclui anos e valores já cobertos por % ou R$."""
    t = re.sub(rf"({_NUM})\s?(?:%|por\s+cento)", " ", text or "", flags=re.I)
    t = re.sub(r"R\$\s?[\d.,]+(?:\s*(?:mil|milh\w+|bilh\w+|trilh\w+))?", " ", t, flags=re.I)
    t = re.sub(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b", " ", t)
    out = []
    for m in _PLAIN.finditer(t):
        raw = m.group(1)
        if re.fullmatch(r"(?:19|20)\d{2}", raw):
            continue  # ano
        out.append(parse_ptbr(raw))
    return out


def extract_periods(text: str) -> list[str]:
    """Períodos citados: 'YYYY-MM-DD', 'YYYY-MM' ou 'YYYY'. Nunca assume mês/ano ausentes."""
    t = fold(text or "")
    found: set[str] = set()
    for d in deterministic.extract_dates(text or ""):
        found.add(d.isoformat())
    for mo, y in _MONTH_YEAR.findall(t):
        found.add(f"{int(y):04d}-{_MONTHS[mo]:02d}")
    for mo, y in _NUM_MONTH_YEAR.findall(t):
        found.add(f"{int(y):04d}-{int(mo):02d}")
    for y in _YEAR.findall(t):
        found.add(y)
    # um ano solto é redundante se já há um período mais específico dentro dele
    found = {p for p in found if not (len(p) == 4 and any(q.startswith(p + "-") for q in found))}
    return sorted(found)


def period_bounds(period: str) -> tuple[date, date]:
    """'2026' / '2026-09' / '2026-09-15' -> (início, fim) inclusivos."""
    parts = period.split("-")
    y = int(parts[0])
    if len(parts) == 1:
        return date(y, 1, 1), date(y, 12, 31)
    m = int(parts[1])
    if len(parts) == 2:
        nxt = date(y + (m == 12), 1 if m == 12 else m + 1, 1)
        return date(y, m, 1), date.fromordinal(nxt.toordinal() - 1)
    d = date(y, m, int(parts[2]))
    return d, d
