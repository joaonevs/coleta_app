"""Busca de CANDIDATOS a evidência para uma afirmação. Retorna sugestões ordenadas por sobreposição
textual/numérica; NÃO classifica nem registra nada: quem decide (pessoa ou chamada explícita à API)
é que escolhe o que vira evidência e com qual relação."""
import re
from sqlalchemy import or_, select
from sqlalchemy.orm import Session
from app.collectors.normalize import domain_of, fold
from app.models import Claim, Document, Source, StatSeries
from app.providers import citation_url, provider_label
from app.verification import deterministic, numbers
from app.verification.assess import similarity
from app.verification.extractor import split_sentences

STOP = set("""a o as os um uma uns umas de do da dos das em no na nos nas por para com sem sob sobre entre
ate ao aos que e ou mas se foi ser sao era eram esta estao como mais menos muito muita ja nao tambem pelo pela
pelos pelas seu sua seus suas esse essa esses essas isso este esta estes estas num numa apos antes durante
segundo conforme ainda quando onde qual quais cujo cuja sera serao tem tinha vai vao pode podem deve devem
disse afirmou informou anunciou ano anos mes meses dia dias""".split())


def keywords(text: str, limit: int = 12) -> list[str]:
    """Palavras relevantes (sem acento, sem stopwords), das mais longas às mais curtas."""
    toks = [t for t in re.findall(r"[a-z0-9]+", fold(text)) if len(t) >= 4 and t not in STOP and not t.isdigit()]
    uniq = list(dict.fromkeys(toks))
    return sorted(uniq, key=lambda t: (-len(t), uniq.index(t)))[:limit]


def _orig_tokens(text: str, limit: int = 8) -> list[str]:
    """Tokens com a grafia original (minúsculas, com acento) para o pré-filtro ILIKE do banco."""
    toks = [t for t in re.findall(r"\w+", text.casefold()) if len(t) >= 4 and fold(t) not in STOP and not t.isdigit()]
    return sorted(dict.fromkeys(toks), key=lambda t: -len(t))[:limit]


def _word_in(word: str, folded_text: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])", folded_text) is not None


def detected_in_claim(text: str) -> dict:
    return {"percentages": numbers.extract_percentages(text), "numbers": numbers.extract_numbers(text),
            "money": deterministic.extract_money(text),
            "periods": numbers.extract_periods(text), "keywords": keywords(text)}


def search_series(session: Session, text: str, limit: int = 10) -> list[dict]:
    """Séries do catálogo cujo nome/comentário tem palavras em comum com `text`."""
    kws = keywords(text)
    pre = _orig_tokens(text)
    if not kws or not pre:
        return []
    stmt = select(StatSeries).where(or_(*[StatSeries.name.ilike(f"%{t}%") for t in pre])).limit(2000)
    scored = []
    for s in session.scalars(stmt):
        name, comment = fold(s.name or ""), fold(s.comment or "")
        in_name = [k for k in kws if _word_in(k, name)]
        in_comment = [k for k in kws if k not in in_name and _word_in(k, comment)]
        score = 2 * len(in_name) + len(in_comment)
        if score:
            scored.append((score, s, in_name + in_comment))
    scored.sort(key=lambda x: (-x[0], -(x[1].values_count or 0), x[1].code))
    return [{"code": s.code, "provider": s.provider, "provider_label": provider_label(s.provider),
             "name": s.name, "unit": s.unit, "multiplier": s.multiplier, "periodicity": s.periodicity,
             "source_acronym": s.source_acronym, "has_values": (s.values_count or 0) > 0,
             "values_count": s.values_count, "score": score, "matched_terms": terms,
             "citation_url": citation_url(s)} for score, s, terms in scored[:limit]]


def series_candidates(session: Session, claim: Claim, limit: int = 10) -> list[dict]:
    return search_series(session, claim.text, limit)


def evidence_candidates(session: Session, claim: Claim, limit: int = 10) -> list[dict]:
    """Trechos de OUTROS documentos coletados (de outros sites) que tratam do mesmo assunto."""
    doc = session.get(Document, claim.document_id)
    host = lambda u: domain_of(u).removeprefix("www.")
    own_host = host(doc.canonical_url) if doc else ""
    exclude = {claim.document_id}
    if doc:
        if doc.duplicate_of_id:
            exclude.add(doc.duplicate_of_id)
        exclude |= set(session.scalars(select(Document.id).where(Document.duplicate_of_id == doc.id)))
    kws, pre = keywords(claim.text), _orig_tokens(claim.text, 6)
    if not kws or not pre:
        return []
    claim_nums = set(numbers.extract_percentages(claim.text)) | set(numbers.extract_numbers(claim.text))
    claim_periods = set(numbers.extract_periods(claim.text))
    stmt = (select(Document, Source).outerjoin(Source, Document.source_id == Source.id)
            .where(Document.id.notin_(exclude), or_(*[Document.text.ilike(f"%{t}%") for t in pre]))
            .order_by(Document.published_at.desc().nulls_last()).limit(300))
    found: list[dict] = []
    for d, src in session.execute(stmt):
        if own_host and host(d.canonical_url) == own_host:
            continue  # mesmo site da afirmação: não é independente
        per_doc = []
        for sent in split_sentences(d.text or ""):
            fs = fold(sent)
            terms = [k for k in kws if _word_in(k, fs)]
            nums = (set(numbers.extract_percentages(sent)) | set(numbers.extract_numbers(sent))) & claim_nums
            per = claim_periods & set(numbers.extract_periods(sent))
            if len(terms) < 2 and not (terms and (nums or per)):
                continue
            score = len(terms) + 3 * len(nums) + 2 * len(per)
            per_doc.append((score, sent, terms, sorted(nums), sorted(per)))
        for score, sent, terms, nums, per in sorted(per_doc, key=lambda x: -x[0])[:2]:
            sim = similarity(claim.text, sent)
            found.append({
                "score": score, "excerpt": sent[:1500], "matched_terms": terms, "matched_numbers": nums,
                "matched_periods": per, "document_id": d.id, "url": d.canonical_url, "title": d.title,
                "domain": host(d.canonical_url), "published_at": d.published_at,
                "source_name": src.name if src else None, "source_sphere": src.sphere if src else None,
                "possible_republication": sim >= 0.8,
                "warning": ("Trecho muito semelhante à afirmação: provável republicação, não confirma "
                            "de forma independente.") if sim >= 0.8 else None,
                "suggested_evidence": {"url": d.canonical_url, "excerpt": sent[:1500],
                                       "document_id": d.id, "relation": None}})
    found.sort(key=lambda x: (-x["score"], x["possible_republication"]))
    return found[:limit]
