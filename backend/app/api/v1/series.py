"""Consulta de séries estatísticas, independente de provedor."""
from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from app import schemas as sc
from app.api.deps import get_db
from app.models import SeriesValue, StatSeries
from app.providers import PROVIDERS, citation_url

router = APIRouter(prefix="/api/v1/series", tags=["séries estatísticas"])


def series_out(s: StatSeries) -> sc.SeriesOut:
    out = sc.SeriesOut.model_validate(s)
    out.provider = s.provider
    out.api_url = citation_url(s)
    return out


def list_impl(db: Session, provider: str | None, q, theme_code, base, status, has_values, limit, offset) -> dict:
    stmt = select(StatSeries).order_by(StatSeries.code)
    if provider:
        stmt = stmt.where(StatSeries.provider == provider)
    if q:
        like = f"%{q.replace('%', '').replace('_', '')}%"
        stmt = stmt.where(or_(StatSeries.name.ilike(like), StatSeries.code.ilike(like), StatSeries.comment.ilike(like)))
    if theme_code is not None:
        stmt = stmt.where(StatSeries.theme_code == theme_code)
    if base:
        stmt = stmt.where(StatSeries.base_name == base)
    if status:
        stmt = stmt.where(StatSeries.status == status)
    if has_values is not None:
        stmt = stmt.where((StatSeries.values_count > 0) if has_values else (StatSeries.values_count == 0))
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    return {"total": total, "items": [series_out(r) for r in db.scalars(stmt.limit(limit).offset(offset))]}


def get_impl(db: Session, code: str, provider: str | None = None) -> sc.SeriesOut:
    s = db.get(StatSeries, code)
    if s is None or (provider and s.provider != provider):
        raise HTTPException(404, "Série não encontrada.")
    return series_out(s)


def values_impl(db: Session, code: str, provider: str | None, start, end, order, limit, offset) -> dict:
    s = db.get(StatSeries, code)
    if s is None or (provider and s.provider != provider):
        raise HTTPException(404, "Série não encontrada.")
    stmt = select(SeriesValue).where(SeriesValue.series_code == code)
    if start:
        stmt = stmt.where(SeriesValue.ref_date >= start)
    if end:
        stmt = stmt.where(SeriesValue.ref_date <= end)
    stmt = stmt.order_by(SeriesValue.ref_date.desc() if order == "desc" else SeriesValue.ref_date)
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    return {"total": total, "items": [sc.ValueOut.model_validate(r) for r in db.scalars(stmt.limit(limit).offset(offset))]}


@router.get("/providers")
def providers():
    """Provedores de séries registrados."""
    return [{"key": p.key, "label": p.label} for p in PROVIDERS.values()]


@router.get("", response_model=sc.Page)
def list_series(db: Session = Depends(get_db), provider: str | None = None, q: str | None = None,
                theme_code: int | None = None, base: str | None = None, status: str | None = None,
                has_values: bool | None = None, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
    return list_impl(db, provider, q, theme_code, base, status, has_values, limit, offset)


@router.get("/{code}", response_model=sc.SeriesOut)
def get_series(code: str, db: Session = Depends(get_db)):
    return get_impl(db, code)


@router.get("/{code}/values", response_model=sc.Page)
def series_values(code: str, db: Session = Depends(get_db), start: date | None = None, end: date | None = None,
                  order: str = Query("asc", pattern="^(asc|desc)$"), limit: int = Query(100, ge=1, le=1000),
                  offset: int = Query(0, ge=0)):
    return values_impl(db, code, None, start, end, order, limit, offset)
