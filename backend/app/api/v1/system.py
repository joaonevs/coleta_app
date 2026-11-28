from datetime import timedelta
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app import schemas as sc
from app.api.deps import get_db
from app.core.config import get_settings
from app.core.security import require_api_key
from app.db.base import utcnow
from app.models import (Claim, Document, ReviewTask, Run, Search, Source, StatSeries, Theme)
from app.services.runs import ACTIVE

VERSION = "0.2.0"

# Rotas SEMPRE públicas (a interface precisa delas antes do login)
public_router = APIRouter(prefix="/api/v1", tags=["sistema"])
# Rotas de leitura (seguem PUBLIC_READ)
router = APIRouter(prefix="/api/v1", tags=["sistema"])
auth_router = APIRouter(prefix="/api/v1", tags=["sistema"], dependencies=[Depends(require_api_key)])


@public_router.get("/config/public")
def public_config():
    s = get_settings()
    from app.ai.llm import get_llm
    configured = get_llm(s) is not None
    return {"version": VERSION, "public_read": s.public_read, "scheduler_enabled": s.scheduler_enabled,
            "write_enabled": bool(s.api_key),
            "llm": {"configured": configured, "provider": s.llm_provider if configured else "none",
                    "model": s.llm_model if configured else None}}


@auth_router.get("/auth/check")
def auth_check():
    return {"ok": True}


@router.get("/stats/overview")
def overview(db: Session = Depends(get_db)):
    count = lambda stmt: db.scalar(stmt) or 0  # noqa: E731
    totals = {
        "documents": count(select(func.count()).select_from(Document)),
        "sources": count(select(func.count()).select_from(Source)),
        "sources_active": count(select(func.count()).select_from(Source).where(Source.active.is_(True))),
        "sources_failing": count(select(func.count()).select_from(Source).where(
            Source.active.is_(True), Source.consecutive_failures > 0)),
        "searches": count(select(func.count()).select_from(Search)),
        "claims": count(select(func.count()).select_from(Claim)),
        "reviews_pending": count(select(func.count()).select_from(ReviewTask).where(ReviewTask.status == "pendente")),
        "series": count(select(func.count()).select_from(StatSeries)),
        "series_with_values": count(select(func.count()).select_from(StatSeries).where(StatSeries.values_count > 0)),
        "themes": count(select(func.count()).select_from(Theme)),
        "runs_active": count(select(func.count()).select_from(Run).where(Run.status.in_(ACTIVE))),
    }
    today = utcnow().date()
    first = today - timedelta(days=13)
    rows = db.execute(select(func.date(Document.collected_at), func.count())
                      .where(Document.collected_at >= utcnow() - timedelta(days=14))
                      .group_by(func.date(Document.collected_at))).all()
    per_day = {str(d)[:10]: n for d, n in rows}
    days = [{"date": (first + timedelta(days=i)).isoformat(),
             "count": per_day.get((first + timedelta(days=i)).isoformat(), 0)} for i in range(14)]
    claims = dict(db.execute(select(Claim.status, func.count()).group_by(Claim.status)).all())
    validation = dict(db.execute(select(Source.validation_status, func.count()).group_by(Source.validation_status)).all())
    recent = db.scalars(select(Run).order_by(Run.id.desc()).limit(8)).all()
    return {"totals": totals, "documents_by_day": days, "claims_by_status": claims,
            "sources_by_validation": validation,
            "recent_runs": [sc.RunOut.model_validate(r) for r in recent]}
