"""Recuperação de contexto para o agente: trechos dos documentos coletados (BM25) e fatos de séries.
Determinística, sem embeddings: simples de auditar e sem custo. O conteúdo recuperado é DADO não confiável."""
import math
import re
from dataclasses import dataclass, field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session
from app.collectors.normalize import domain_of, fold
from app.models import Document, SeriesValue, Source, StatSeries
from app.verification import numbers
from app.verification.candidates import STOP, _orig_tokens, search_series
from app.verification.extractor import split_sentences

K1, B = 1.5, 0.75


@dataclass
class Passage:
    id: str
    kind: str  # documento | serie
    title: str | None
    url: str | None
    domain: str | None
    text: str
    score: float = 0.0
    document_id: int | None = None
    series_code: str | None = None
    published_at: str | None = None
    source_name: str | None = None


@dataclass
class Retrieval:
    passages: list[Passage] = field(default_factory=list)  # documentos
    series: list[Passage] = field(default_factory=list)    # fatos de séries
    keywords: list[str] = field(default_factory=list)
    coverage: float = 0.0  # fração das palavras da pergunta presentes nos trechos escolhidos
    top_score: float = 0.0
    candidates: int = 0

    @property
    def all(self) -> list[Passage]:
        return [*self.passages, *self.series]

    @property
    def enough(self) -> bool:
        """Heurística de suficiência: algum trecho com boa cobertura das palavras da pergunta, ou fato de série."""
        return bool(self.series) or (bool(self.passages) and self.coverage >= 0.5)


def tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", fold(text)) if len(t) >= 3 and t not in STOP]


def split_passages(text: str, max_chars: int = 900) -> list[str]:
    paras = [p.strip() for p in re.split(r"\n\s*\n|\n", text or "") if p.strip()]
    out, buf = [], ""
    for p in paras:
        pieces = [p] if len(p) <= max_chars else _chunk_sentences(p, max_chars)
        for piece in pieces:
            if buf and len(buf) + len(piece) + 1 > max_chars:
                out.append(buf); buf = piece
            else:
                buf = f"{buf} {piece}".strip()
    if buf:
        out.append(buf)
    return out


def _chunk_sentences(text: str, max_chars: int) -> list[str]:
    out, buf = [], ""
    for s in split_sentences(text) or [text]:
        s = s[:max_chars]
        if buf and len(buf) + len(s) + 1 > max_chars:
            out.append(buf); buf = s
        else:
            buf = f"{buf} {s}".strip()
    if buf:
        out.append(buf)
    return out


def retrieve(session: Session, question: str, top_k: int = 6, max_per_doc: int = 2, max_docs: int = 400,
             max_series: int = 2) -> Retrieval:
    kws = list(dict.fromkeys(tokenize(question)))
    res = Retrieval(keywords=kws)
    if not kws:
        return res
    pre = {*(_orig_tokens(question, 8)), *kws[:8]}
    stmt = (select(Document, Source).outerjoin(Source, Document.source_id == Source.id)
            .where(Document.duplicate_of_id.is_(None),
                   or_(*[Document.text.ilike(f"%{t}%") for t in pre], *[Document.title.ilike(f"%{t}%") for t in pre]))
            .order_by(Document.published_at.desc().nulls_last(), Document.id.desc()).limit(max_docs))
    chunks = []  # (doc, src, texto, tokens, título_tokens)
    for d, src in session.execute(stmt):
        title_toks = set(tokenize(d.title or ""))
        for chunk in split_passages(d.text or "")[:40]:
            toks = tokenize(chunk)
            if any(k in toks for k in kws) or any(k in title_toks for k in kws):
                chunks.append((d, src, chunk, toks, title_toks))
    res.candidates = len(chunks)
    if chunks:
        n = len(chunks)
        avg = sum(len(c[3]) for c in chunks) / n or 1
        df = {k: sum(1 for c in chunks if k in c[3]) for k in kws}
        idf = {k: math.log(1 + (n - df[k] + 0.5) / (df[k] + 0.5)) for k in kws}
        scored = []
        for d, src, text, toks, tt in chunks:
            tf, ln = {}, len(toks) or 1
            for t in toks:
                tf[t] = tf.get(t, 0) + 1
            sc = sum(idf[k] * tf[k] * (K1 + 1) / (tf[k] + K1 * (1 - B + B * ln / avg)) for k in kws if k in tf)
            sc += sum(0.5 * idf[k] for k in kws if k in tt)  # bônus por palavra no título
            if sc > 0:
                scored.append((sc, d, src, text, toks))
        scored.sort(key=lambda x: -x[0])
        per_doc: dict[int, int] = {}
        for sc, d, src, text, toks in scored:
            if per_doc.get(d.id, 0) >= max_per_doc:
                continue
            per_doc[d.id] = per_doc.get(d.id, 0) + 1
            res.passages.append(Passage(
                id=f"D{len(res.passages) + 1}", kind="documento", title=d.title, url=d.canonical_url,
                domain=domain_of(d.canonical_url).removeprefix("www."), text=text, score=round(sc, 3),
                document_id=d.id, published_at=d.published_at.isoformat() if d.published_at else None,
                source_name=src.name if src else None))
            if len(res.passages) >= top_k:
                break
        covered = set().union(*[set(tokenize(p.text)) for p in res.passages]) if res.passages else set()
        res.coverage = round(sum(1 for k in kws if k in covered) / len(kws), 2)
        res.top_score = res.passages[0].score if res.passages else 0.0
    res.series = series_facts(session, question, max_series)
    return res


def series_facts(session: Session, text: str, limit: int = 2) -> list[Passage]:
    """Séries sincronizadas que casam com a pergunta, com os valores do período citado (ou os mais recentes)."""
    out = []
    periods = numbers.extract_periods(text)
    for c in search_series(session, text, 10):
        if len(out) >= limit:
            break
        if not c["has_values"] or c["score"] < 2:
            continue
        q = select(SeriesValue).where(SeriesValue.series_code == c["code"], SeriesValue.value.is_not(None))
        points = []
        if periods:
            lo, hi = numbers.period_bounds(periods[0])
            points = list(session.scalars(q.where(SeriesValue.ref_date >= lo, SeriesValue.ref_date <= hi)
                                          .order_by(SeriesValue.ref_date).limit(6)))
        if not points:
            points = list(reversed(list(session.scalars(q.order_by(SeriesValue.ref_date.desc()).limit(3)))))
        if not points:
            continue
        vals = "; ".join(f"{p.ref_date.isoformat()} = {p.value:g}" for p in points)
        meta = [m for m in (c["unit"], f"multiplicador: {c['multiplier']}" if c["multiplier"] not in (None, "", "-") else None,
                            f"fonte original: {c['source_acronym']}" if c["source_acronym"] else None) if m]
        out.append(Passage(id=f"S{len(out) + 1}", kind="serie", title=c["name"], url=c["citation_url"],
                           domain=domain_of(c["citation_url"] or "").removeprefix("www."),
                           text=f"Série {c['code']} «{c['name']}» ({'; '.join(meta)}): {vals}",
                           score=float(c["score"]), series_code=c["code"], source_name=c["provider_label"]))
    return out
