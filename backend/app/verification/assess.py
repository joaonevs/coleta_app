"""Avaliação explicável de uma afirmação a partir das evidências registradas.

Princípios codificados aqui:
- ausência de evidência => inconclusiva (nunca 'falsa');
- republicações/mesma origem contam como UMA confirmação independente;
- contradição nunca vira 'contradita' automaticamente: vai para revisão humana;
- a pontuação é um indicador operacional de força das evidências, NÃO uma probabilidade.
"""
import re
import unicodedata
from dataclasses import dataclass, field
from app.verification import deterministic

SIMILARITY_THRESHOLD = 0.8


@dataclass
class EvidenceView:
    id: int
    domain: str
    excerpt: str
    relation: str  # apoio | contradicao | contexto
    is_primary: bool = False
    content_hash: str | None = None  # hash do documento de origem, se houver
    origin: str | None = None  # origem dos dados (ex.: IBGE); mesma origem => não independentes


@dataclass
class Assessment:
    status: str
    explanation: str
    strength: float
    factors: dict = field(default_factory=dict)
    needs_review: bool = False
    review_reason: str | None = None
    suggested_status: str | None = None
    notes: list[str] = field(default_factory=list)


def _norm_origin(o: str | None) -> str:
    t = unicodedata.normalize("NFKD", (o or "").casefold().strip())
    return "".join(c for c in t if not unicodedata.combining(c))


def _shingles(text: str, k: int = 5) -> set[str]:
    w = re.findall(r"\w+", text.lower())
    return {" ".join(w[i:i + k]) for i in range(max(1, len(w) - k + 1))}


def similarity(a: str, b: str) -> float:
    sa, sb = _shingles(a), _shingles(b)
    return len(sa & sb) / len(sa | sb) if sa and sb else 0.0


def independent_groups(items: list[EvidenceView]) -> list[list[EvidenceView]]:
    """Agrupa evidências que NÃO são independentes: mesmo domínio, mesma ORIGEM dos dados, mesmo
    hash de documento ou trechos quase idênticos (republicação de um mesmo comunicado)."""
    parent = list(range(len(items)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            a, b = items[i], items[j]
            same = (a.domain == b.domain or (a.content_hash and a.content_hash == b.content_hash)
                    or (_norm_origin(a.origin) and _norm_origin(a.origin) == _norm_origin(b.origin))
                    or similarity(a.excerpt, b.excerpt) >= SIMILARITY_THRESHOLD)
            if same:
                parent[find(i)] = find(j)
    groups: dict[int, list[EvidenceView]] = {}
    for i, it in enumerate(items):
        groups.setdefault(find(i), []).append(it)
    return list(groups.values())


def assess(claim_text: str, evidence: list[EvidenceView], high_impact: bool = False) -> Assessment:
    sup = [e for e in evidence if e.relation == "apoio"]
    con = [e for e in evidence if e.relation == "contradicao"]
    sup_g, con_g = independent_groups(sup), independent_groups(con)
    has_primary_sup = any(e.is_primary for e in sup)
    has_primary_con = any(e.is_primary for e in con)

    notes: list[str] = []
    for e in sup:
        notes += [f"[evidência {e.id}] {n}" for n in deterministic.compare(claim_text, e.excerpt)]

    strength = round(min(1.0, (0.4 if has_primary_sup else 0) + 0.2 * min(len(sup_g), 3)
                         + (0.2 if not con else 0) - (0.2 if notes else 0)), 2)
    factors = {"evidencias_apoio": len(sup), "evidencias_contradicao": len(con),
               "grupos_independentes_apoio": len(sup_g), "grupos_independentes_contradicao": len(con_g),
               "documento_primario_apoio": has_primary_sup, "documento_primario_contradicao": has_primary_con,
               "divergencias_deterministicas": len(notes), "alto_impacto": high_impact,
               "aviso": "Indicador operacional de força das evidências; não é probabilidade de veracidade."}

    def done(status, expl, review=None, suggested=None, s=strength):
        return Assessment(status, expl, s, factors, bool(review), review, suggested, notes)

    if not sup and not con:
        return done("inconclusiva", "Nenhuma evidência registrada. Ausência de evidência não indica "
                    "falsidade: a afirmação permanece inconclusiva.", s=0.0)
    if con and sup:
        return done("aguardando_revisao", f"Evidências conflitantes: {len(sup_g)} grupo(s) independente(s) "
                    f"de apoio e {len(con_g)} de contradição. Ambas foram preservadas.",
                    "Divergência entre fontes", "inconclusiva")
    if con:
        if has_primary_con or len(con_g) >= 2:
            return done("aguardando_revisao", "Há evidência contrária com documento primário ou de fontes "
                        "independentes. Contradição exige confirmação humana antes de ser publicada.",
                        "Possível contradição", "contradita")
        return done("inconclusiva", "Apenas uma fonte secundária contradiz a afirmação; insuficiente.",
                    "Contradição de fonte única", "inconclusiva")
    # apenas apoio
    if notes:
        return done("aguardando_revisao", "Há apoio, mas com divergência de valores/datas entre a afirmação "
                    "e a evidência. Verifique escopo, período e versão do documento.",
                    "Divergência numérica/temporal", "parcialmente_corroborada")
    if has_primary_sup or len(sup_g) >= 2:
        if high_impact:
            return done("aguardando_revisao", "Evidências favoráveis suficientes, mas a afirmação é de alto "
                        "impacto e requer revisão humana.", "Alto impacto", "corroborada")
        base = "documento primário" if has_primary_sup else f"{len(sup_g)} fontes independentes"
        return done("corroborada", f"Sustentada por {base}, nos limites do que foi verificado.")
    n = len(sup)
    return done("inconclusiva", f"Apenas uma fonte independente ({n} registro(s), incluindo republicações) "
                "e sem documento primário: insuficiente para corroborar.")
