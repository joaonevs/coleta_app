import re

from app.collectors.normalize import fold  # noqa: F401 (reexportado)


def matched_terms(text: str | None, terms: list[str]) -> list[str]:
    """Termos (sem acento/caixa) presentes no texto, como palavra/expressão inteira."""
    hay = fold(text or "")
    out = []
    for term in terms:
        t = fold(term).strip()
        if t and re.search(rf"(?<!\w){re.escape(t)}(?!\w)", hay):
            out.append(term)
    return out
