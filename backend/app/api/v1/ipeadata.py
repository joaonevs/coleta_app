from datetime import date
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app import schemas as sc
from app.api import deps  # noqa: F401
from app.api.deps import get_db
from app.api.v1 import series as series_api
from app.core.security import require_api_key
from app.models import StatSeries, Theme
from app.services import runs as runsvc
from app.services.ipeadata_sync import run_ipeadata

router = APIRouter(prefix="/api/v1/ipeadata", tags=["ipeadata"])


@router.post("/sync", response_model=sc.RunOut, status_code=202, dependencies=[Depends(require_api_key)])
def sync(body: sc.IpeadataSyncIn, request: Request, bg: BackgroundTasks, db: Session = Depends(get_db)):
    """scope='catalogo': temas + metadados de todas as séries.
    scope='valores': valores das séries indicadas (series_codes) ou dos temas (theme_codes, com subtemas)."""
    params = body.model_dump(exclude_none=True)
    run, created = runsvc.create_run(db, "ipeadata", params)
    if created:
        factory, ff = request.app.state.session_factory, request.app.state.fetcher_factory
        bg.add_task(runsvc.execute_run, factory, run.id, lambda s, r: run_ipeadata(s, r, ff()))
    return run


@router.get("/themes", response_model=list[sc.ThemeOut])
def themes(db: Session = Depends(get_db)):
    rows = db.scalars(select(Theme).order_by(Theme.parent_code.nulls_first(), Theme.name)).all()
    counts = dict(db.execute(select(StatSeries.theme_code, func.count()).where(StatSeries.provider == "ipeadata")
                             .group_by(StatSeries.theme_code)).all())
    known = {t.code for t in rows}
    return [sc.ThemeOut(code=t.code, parent_code=t.parent_code, name=t.name, series_count=counts.get(t.code, 0),
                        parent_known=t.parent_code is None or t.parent_code in known) for t in rows]


@router.get("/series", response_model=sc.Page)
def list_series(db: Session = Depends(get_db), q: str | None = None, theme_code: int | None = None,
                base: str | None = None, status: str | None = None, has_values: bool | None = None,
                limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
    return series_api.list_impl(db, "ipeadata", q, theme_code, base, status, has_values, limit, offset)


@router.get("/series/{code}", response_model=sc.SeriesOut)
def get_series(code: str, db: Session = Depends(get_db)):
    return series_api.get_impl(db, code, "ipeadata")


@router.get("/series/{code}/values", response_model=sc.Page)
def series_values(code: str, db: Session = Depends(get_db), start: date | None = None,
                  end: date | None = None, order: str = Query("asc", pattern="^(asc|desc)$"),
                  limit: int = Query(100, ge=1, le=1000), offset: int = Query(0, ge=0)):
    return series_api.values_impl(db, code, "ipeadata", start, end, order, limit, offset)
