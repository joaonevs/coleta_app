import hashlib
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.collectors.normalize import content_hash, domain_of, normalize_url
from app.db.base import utcnow
from app.models import Claim, Document, Evidence, ReviewTask, Run
from app.verification.assess import Assessment, EvidenceView, assess
from app.verification.extractor import extract_claims

HUMAN_STATUSES = ("corroborada", "contradita", "parcialmente_corroborada", "fora_de_contexto",
                  "desatualizada", "inconclusiva")


def _h(text: str) -> str:
    return hashlib.sha256(" ".join(text.split()).encode()).hexdigest()


def create_claim(session: Session, document_id: int, text: str, **kw) -> Claim:
    if session.get(Document, document_id) is None:
        raise LookupError("Documento não encontrado.")
    th = _h(text)
    existing = session.scalar(select(Claim).where(Claim.document_id == document_id, Claim.text_hash == th))
    if existing:
        return existing
    claim = Claim(document_id=document_id, text=text, text_hash=th, **kw)
    session.add(claim)
    session.commit()
    return claim


def extract_for_document(session: Session, document_id: int) -> list[Claim]:
    doc = session.get(Document, document_id)
    if doc is None:
        raise LookupError("Documento não encontrado.")
    claims = []
    for c in extract_claims(doc.text):
        claims.append(create_claim(session, document_id, c.text, context=c.context,
                                   attributed_to=c.attributed_to, extraction_method="heuristica_v1"))
    return claims


def add_evidence(session: Session, claim: Claim, *, url: str, excerpt: str, relation: str,
                 is_primary: bool = False, document_id: int | None = None,
                 registered_by: str = "api", origin: str | None = None) -> Evidence:
    doc = session.get(Document, document_id) if document_id else None
    if document_id and doc is None:
        raise LookupError("Documento de evidência não encontrado.")
    ev = Evidence(claim_id=claim.id, document_id=document_id, source_id=doc.source_id if doc else None,
                  url=url, domain=domain_of(url), excerpt=excerpt, excerpt_hash=_h(excerpt),
                  relation=relation, is_primary=is_primary, origin=(origin or None), registered_by=registered_by,
                  registered_at=utcnow())
    try:
        with session.begin_nested():
            session.add(ev)
            session.flush()
    except IntegrityError:  # mesma evidência já registrada
        return session.scalar(select(Evidence).where(Evidence.claim_id == claim.id, Evidence.url == url,
                                                     Evidence.excerpt_hash == ev.excerpt_hash))
    session.commit()
    return ev


def verify_claim(session: Session, claim_id: int) -> tuple[Claim, Assessment, Run]:
    claim = session.get(Claim, claim_id)
    if claim is None:
        raise LookupError("Afirmação não encontrada.")
    views = []
    for e in claim.evidence:
        dh = session.get(Document, e.document_id).content_hash if e.document_id else None
        views.append(EvidenceView(e.id, e.domain, e.excerpt, e.relation, e.is_primary, dh, e.origin))
    a = assess(claim.text, views, claim.high_impact)
    now = utcnow()
    claim.status, claim.status_explanation = a.status, a.explanation
    claim.evidence_strength, claim.analyzed_at = a.strength, now
    if a.needs_review and not session.scalar(select(ReviewTask).where(
            ReviewTask.claim_id == claim.id, ReviewTask.status == "pendente")):
        session.add(ReviewTask(claim_id=claim.id, reason=a.review_reason or "Revisão necessária",
                               priority=1 if claim.high_impact else 5))
    run = Run(kind="verificacao", status="concluida", created_at=now, started_at=now, finished_at=now,
              attempts=1, params={"claim_id": claim.id},
              result={"status": a.status, "strength": a.strength, "factors": a.factors,
                      "suggested_status": a.suggested_status, "notes": a.notes,
                      "method": "regras_deterministicas_v1", "model": None,
                      "limitations": "Análise baseada somente nas evidências registradas; "
                                     "sem busca automática nem modelo de IA nesta versão."},
              errors=[])
    session.add(run)
    session.commit()
    return claim, a, run


def decide_review(session: Session, task_id: int, reviewer: str, decision: str, justification: str) -> ReviewTask:
    if decision not in HUMAN_STATUSES:
        raise ValueError(f"Decisão inválida. Use: {', '.join(HUMAN_STATUSES)}")
    if len(justification.strip()) < 10:
        raise ValueError("Justificativa obrigatória (mín. 10 caracteres).")
    task = session.get(ReviewTask, task_id)
    if task is None:
        raise LookupError("Tarefa de revisão não encontrada.")
    if task.status != "pendente":
        raise ValueError("Tarefa já decidida.")
    task.status, task.reviewer, task.decision = "decidida", reviewer, decision
    task.justification, task.decided_at = justification, utcnow()
    claim = session.get(Claim, task.claim_id)
    claim.status = decision
    claim.status_explanation = f"Decisão humana ({reviewer}): {justification}"
    session.commit()
    return task
