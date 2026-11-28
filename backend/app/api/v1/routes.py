from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app import schemas as sc
from app.api.deps import get_db
from app.collectors.normalize import domain_of, normalize_url
from app.core.security import require_api_key
from app.discovery.service import run_discovery, validate_source
from app.models import Claim, Document, DocumentVersion, Evidence, ReviewTask, Run, Search, Source
from app.services import runs as runsvc
from app.services.collection import run_collection
from app.verification import service as vsvc

router = APIRouter(prefix="/api/v1")
auth = [Depends(require_api_key)]


def _page(db: Session, q, out_schema, limit: int, offset: int) -> dict:
    total = db.scalar(select(func.count()).select_from(q.order_by(None).subquery()))
    rows = db.scalars(q.limit(limit).offset(offset)).all()
    return {"total": total, "items": [out_schema.model_validate(r) for r in rows]}


# ---- Fontes
@router.post("/sources", response_model=sc.SourceOut, status_code=201, dependencies=auth)
def create_source(body: sc.SourceIn, db: Session = Depends(get_db)):
    url = normalize_url(str(body.url))
    if db.scalar(select(Source).where(Source.url == url)):
        raise HTTPException(409, "Fonte já cadastrada.")
    src = Source(**body.model_dump(exclude={"url", "crawl"}), url=url, domain=domain_of(url),
                 meta={"crawl": body.crawl.model_dump()} if body.crawl else None)
    db.add(src)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Fonte já cadastrada.")
    return src


@router.get("/sources", response_model=sc.Page)
def list_sources(db: Session = Depends(get_db), sphere: str | None = None, active: bool | None = None,
                 limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
    q = select(Source).order_by(Source.id)
    if sphere:
        q = q.where(Source.sphere == sphere)
    if active is not None:
        q = q.where(Source.active == active)
    return _page(db, q, sc.SourceOut, limit, offset)


@router.patch("/sources/{sid}", response_model=sc.SourceOut, dependencies=auth)
def patch_source(sid: int, body: sc.SourcePatch, db: Session = Depends(get_db)):
    src = db.get(Source, sid) or _404("Fonte")
    data = body.model_dump(exclude_unset=True)
    if "crawl" in data:
        data.pop("crawl")
        crawl = body.crawl.model_dump() if body.crawl else None  # config completa, com padrões
        if crawl and src.source_type != "html":
            raise HTTPException(422, "'crawl' só se aplica a fontes do tipo 'html'.")
        meta = dict(src.meta or {})
        meta.pop("crawl", None)
        if crawl:
            meta["crawl"] = crawl
        src.meta = meta
    for k, v in data.items():
        setattr(src, k, v)
    db.commit()
    return src


@router.delete("/sources/{sid}", status_code=204, dependencies=auth)
def delete_source(sid: int, db: Session = Depends(get_db)):
    src = db.get(Source, sid) or _404("Fonte")
    if db.scalar(select(func.count()).select_from(Document).where(Document.source_id == sid)):
        raise HTTPException(409, "A fonte já tem documentos coletados e não pode ser excluída. "
                                 "Desative-a (active=false) para parar a coleta e manter o histórico.")
    db.delete(src)
    db.commit()


@router.post("/sources/{sid}/validate", response_model=sc.SourceOut, dependencies=auth)
def validate(sid: int, request: Request, db: Session = Depends(get_db)):
    src = db.get(Source, sid) or _404("Fonte")
    return validate_source(db, src, request.app.state.fetcher_factory())


# ---- Pesquisas
@router.post("/searches", response_model=sc.SearchOut, status_code=201, dependencies=auth)
def create_search(body: sc.SearchIn, db: Session = Depends(get_db)):
    if db.scalar(select(Search).where(Search.name == body.name)):
        raise HTTPException(409, "Já existe pesquisa com esse nome.")
    s = Search(**body.model_dump())
    db.add(s)
    db.commit()
    return s


@router.patch("/searches/{sid}", response_model=sc.SearchOut, dependencies=auth)
def patch_search(sid: int, body: sc.SearchPatch, db: Session = Depends(get_db)):
    s = db.get(Search, sid) or _404("Pesquisa")
    data = body.model_dump(exclude_unset=True)
    if "name" in data and data["name"] != s.name and db.scalar(select(Search).where(Search.name == data["name"])):
        raise HTTPException(409, "Já existe pesquisa com esse nome.")
    if "terms" in data:
        terms = [t.strip() for t in data["terms"] if t and t.strip()]
        if not terms:
            raise HTTPException(422, "Informe ao menos um termo.")
        data["terms"] = terms
    for k, v in data.items():
        setattr(s, k, v)
    db.commit()
    return s


@router.delete("/searches/{sid}", status_code=204, dependencies=auth)
def delete_search(sid: int, db: Session = Depends(get_db)):
    db.delete(db.get(Search, sid) or _404("Pesquisa"))
    db.commit()


@router.get("/searches", response_model=list[sc.SearchOut])
def list_searches(db: Session = Depends(get_db)):
    return db.scalars(select(Search).order_by(Search.id)).all()


# ---- Execuções
def _launch(request: Request, bg: BackgroundTasks, db: Session, kind: str, params: dict, work):
    run, created = runsvc.create_run(db, kind, params)
    if created:
        factory, fetcher_factory = request.app.state.session_factory, request.app.state.fetcher_factory
        bg.add_task(runsvc.execute_run, factory, run.id, lambda s, r: work(s, r, fetcher_factory()))
    return run


@router.post("/discovery/run", response_model=sc.RunOut, status_code=202, dependencies=auth)
def start_discovery(body: sc.DiscoveryRunIn, request: Request, bg: BackgroundTasks,
                    db: Session = Depends(get_db)):
    if not body.search_id and not body.terms:
        raise HTTPException(422, "Informe search_id ou terms.")
    if body.search_id and not db.get(Search, body.search_id):
        raise HTTPException(404, "Pesquisa não encontrada.")
    params = body.model_dump(exclude_none=True)
    return _launch(request, bg, db, "descoberta", params, run_discovery)


@router.post("/collection/run", response_model=sc.RunOut, status_code=202, dependencies=auth)
def start_collection(body: sc.CollectionRunIn, request: Request, bg: BackgroundTasks,
                     db: Session = Depends(get_db)):
    return _launch(request, bg, db, "coleta", body.model_dump(exclude_none=True), run_collection)


@router.get("/runs", response_model=sc.Page)
def list_runs(db: Session = Depends(get_db), kind: str | None = None, status: str | None = None,
              active: bool | None = None, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
    q = select(Run).order_by(Run.id.desc())
    if kind:
        q = q.where(Run.kind == kind)
    if status:
        q = q.where(Run.status == status)
    if active is not None:
        q = q.where(Run.status.in_(runsvc.ACTIVE) if active else Run.status.notin_(runsvc.ACTIVE))
    return _page(db, q, sc.RunOut, limit, offset)


@router.post("/runs/{rid}/cancel", response_model=sc.RunOut, dependencies=auth)
def cancel_run(rid: int, db: Session = Depends(get_db)):
    run = db.get(Run, rid) or _404("Execução")
    if run.status not in runsvc.ACTIVE:
        raise HTTPException(409, "A execução já terminou.")
    run.cancel_requested = True
    run.progress_label = "Cancelamento solicitado…"
    db.commit()
    return run


@router.get("/runs/{rid}", response_model=sc.RunOut)
def get_run(rid: int, db: Session = Depends(get_db)):
    return db.get(Run, rid) or _404("Execução")


# ---- Documentos
@router.get("/documents", response_model=sc.Page)
def list_documents(db: Session = Depends(get_db), q: str | None = None, source_id: int | None = None,
                   extraction_state: str | None = None, hide_duplicates: bool = False,
                   collected_from: datetime | None = None, collected_to: datetime | None = None,
                   limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
    stmt = select(Document).order_by(Document.published_at.desc().nulls_last(), Document.id.desc())
    if source_id:
        stmt = stmt.where(Document.source_id == source_id)
    if extraction_state:
        stmt = stmt.where(Document.extraction_state == extraction_state)
    if hide_duplicates:
        stmt = stmt.where(Document.duplicate_of_id.is_(None))
    if collected_from:
        stmt = stmt.where(Document.collected_at >= collected_from)
    if collected_to:
        stmt = stmt.where(Document.collected_at <= collected_to)
    if q:
        like = f"%{q.replace('%', '').replace('_', '')}%"
        stmt = stmt.where(or_(Document.title.ilike(like), Document.text.ilike(like)))
    return _page(db, stmt, sc.DocumentOut, limit, offset)


@router.get("/documents/{did}", response_model=sc.DocumentDetail)
def get_document(did: int, db: Session = Depends(get_db)):
    return db.get(Document, did) or _404("Documento")


@router.get("/documents/{did}/versions/{vid}", response_model=sc.VersionDetail)
def get_document_version(did: int, vid: int, db: Session = Depends(get_db)):
    v = db.get(DocumentVersion, vid)
    if v is None or v.document_id != did:
        raise HTTPException(404, "Versão não encontrada.")
    return v


# ---- Afirmações e evidências
@router.post("/claims", response_model=sc.ClaimOut, status_code=201, dependencies=auth)
def create_claim(body: sc.ClaimIn, db: Session = Depends(get_db)):
    try:
        return vsvc.create_claim(db, body.document_id, body.text, context=body.context, topic=body.topic,
                                 attributed_to=body.attributed_to, high_impact=body.high_impact)
    except LookupError as e:
        raise HTTPException(404, str(e))


@router.post("/documents/{did}/extract-claims", response_model=list[sc.ClaimOut], dependencies=auth)
def extract_claims(did: int, db: Session = Depends(get_db)):
    try:
        return vsvc.extract_for_document(db, did)
    except LookupError as e:
        raise HTTPException(404, str(e))


@router.get("/claims", response_model=sc.Page)
def list_claims(db: Session = Depends(get_db), status: str | None = None, document_id: int | None = None,
                limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
    q = select(Claim).order_by(Claim.id.desc())
    if status:
        q = q.where(Claim.status == status)
    if document_id:
        q = q.where(Claim.document_id == document_id)
    return _page(db, q, sc.ClaimOut, limit, offset)


@router.get("/claims/{cid}", response_model=sc.ClaimOut)
def get_claim(cid: int, db: Session = Depends(get_db)):
    return db.get(Claim, cid) or _404("Afirmação")


@router.post("/claims/{cid}/evidence", response_model=sc.EvidenceOut, status_code=201, dependencies=auth)
def add_evidence(cid: int, body: sc.EvidenceIn, db: Session = Depends(get_db)):
    claim = db.get(Claim, cid) or _404("Afirmação")
    try:
        return vsvc.add_evidence(db, claim, url=str(body.url), excerpt=body.excerpt, relation=body.relation,
                                 is_primary=body.is_primary, document_id=body.document_id,
                                 registered_by=body.registered_by, origin=body.origin)
    except LookupError as e:
        raise HTTPException(404, str(e))


@router.get("/claims/{cid}/evidence", response_model=list[sc.EvidenceOut])
def list_evidence(cid: int, db: Session = Depends(get_db)):
    db.get(Claim, cid) or _404("Afirmação")
    return db.scalars(select(Evidence).where(Evidence.claim_id == cid).order_by(Evidence.id)).all()


@router.post("/claims/{cid}/verify", dependencies=auth)
def verify(cid: int, db: Session = Depends(get_db)):
    try:
        claim, a, run = vsvc.verify_claim(db, cid)
    except LookupError as e:
        raise HTTPException(404, str(e))
    return {"run_id": run.id, "claim": sc.ClaimOut.model_validate(claim),
            "factors": a.factors, "suggested_status": a.suggested_status,
            "needs_review": a.needs_review, "notes": a.notes}


# ---- Revisão humana
@router.get("/reviews", response_model=sc.Page)
def list_reviews(db: Session = Depends(get_db), status: str = "pendente",
                 limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
    q = select(ReviewTask).where(ReviewTask.status == status).order_by(ReviewTask.priority, ReviewTask.id)
    return _page(db, q, sc.ReviewOut, limit, offset)


@router.post("/reviews/{tid}/decision", response_model=sc.ReviewOut, dependencies=auth)
def decide(tid: int, body: sc.ReviewDecisionIn, db: Session = Depends(get_db)):
    try:
        return vsvc.decide_review(db, tid, body.reviewer, body.decision, body.justification)
    except LookupError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))


def _404(what: str):
    raise HTTPException(404, f"{what} não encontrada.")
