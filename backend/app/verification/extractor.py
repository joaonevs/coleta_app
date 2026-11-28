"""Extração de afirmações candidatas (heurística, SEM IA). Separada da verificação.
Produz candidatas para triagem; não afirma que sejam verdadeiras nem falsas."""
import re
from dataclasses import dataclass

_VERBS = r"(anunciou|aprovou|rejeitou|publicou|cancelou|assinou|concluiu|contratou|liberou|investiu|" \
         r"autorizou|sancionou|vetou|homologou|licitou|pagou|repassou|inaugurou|suspendeu|revogou|nomeou)"
_FACT = re.compile(rf"(R\$\s?[\d\.,]+|\d{{1,2}}/\d{{1,2}}/\d{{2,4}}|\b\d{{4}}\b|\d+\s?%|\b{_VERBS}\b)", re.I)
_HEDGE = re.compile(r"\b(acredito|acho|talvez|parece|poderia|poderá|deveria|supostamente|segundo especialistas|"
                    r"na minha opinião|pode ser)\b", re.I)
_ATTR = re.compile(r"^(?:segundo|de acordo com)\s+(?:o|a|os|as)?\s*([^,]{3,80}),", re.I)


@dataclass
class CandidateClaim:
    text: str
    context: str
    attributed_to: str | None
    needs_review: bool  # hedge/opinião detectada: não tratar como fato sem revisão


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[\.\?\!])\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ“\"])", text.strip())
    return [p.strip() for p in parts if p.strip()]


def extract_claims(text: str | None, max_claims: int = 20) -> list[CandidateClaim]:
    if not text:
        return []
    sents = split_sentences(text)
    out: list[CandidateClaim] = []
    for i, s in enumerate(sents):
        if not (40 <= len(s) <= 400) or s.endswith("?") or not _FACT.search(s):
            continue
        ctx = " ".join(sents[max(0, i - 1): i + 2])
        m = _ATTR.match(s)
        out.append(CandidateClaim(s, ctx, m.group(1).strip() if m else None, bool(_HEDGE.search(s))))
        if len(out) >= max_claims:
            break
    return out
