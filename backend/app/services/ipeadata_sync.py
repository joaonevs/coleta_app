"""Sincronização do catálogo e dos valores do Ipeadata com o banco (idempotente)."""
import logging
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.collectors.ipeadata import IpeadataClient, IpeadataError, SeriesRec
from app.collectors.safe_fetch import SafeFetcher
from app.db.base import utcnow
from app.models import Run, SeriesValue, StatSeries, Theme
from app.services.runs import add_error, tick

log = logging.getLogger(__name__)
SERIES_FIELDS = ("name", "comment", "base_name", "source_acronym", "source_name", "source_url",
                 "periodicity", "unit", "multiplier", "status", "theme_code", "country_code",
                 "is_numeric", "provider_updated_at")


def _bump(run: Run, attr: str, n: int = 1) -> None:
    setattr(run, attr, (getattr(run, attr) or 0) + n)


def sync_themes(session: Session, client: IpeadataClient, run: Run) -> dict:
    recs = client.themes()
    existing = {t.code: t for t in session.scalars(select(Theme))}
    now = utcnow()
    for r in recs:
        run.items_found = (run.items_found or 0) + 1
        t = existing.get(r.code)
        if t is None:
            session.add(Theme(code=r.code, parent_code=r.parent_code, name=r.name, synced_at=now))
            _bump(run, "items_new")
        elif (t.parent_code, t.name) != (r.parent_code, r.name):
            t.parent_code, t.name, t.synced_at = r.parent_code, r.name, now
            _bump(run, "items_updated")
        else:
            _bump(run, "items_unchanged")
    session.commit()
    codes = {r.code for r in recs}
    missing = sorted({r.parent_code for r in recs if r.parent_code is not None and r.parent_code not in codes})
    return {"themes": len(recs), "parent_codes_not_listed_by_provider": missing}


def _upsert_series_page(session: Session, recs: list[SeriesRec], run: Run) -> None:
    now = utcnow()
    existing = {s.code: s for s in session.scalars(
        select(StatSeries).where(StatSeries.code.in_([r.code for r in recs])))}
    for r in recs:
        run.items_found = (run.items_found or 0) + 1
        s = existing.get(r.code)
        if s is None:
            session.add(StatSeries(code=r.code, synced_at=now, **{f: getattr(r, f) for f in SERIES_FIELDS}))
            _bump(run, "items_new")
            continue
        changed = [f for f in SERIES_FIELDS if _norm(getattr(s, f)) != _norm(getattr(r, f))]
        if changed:
            for f in changed:
                setattr(s, f, getattr(r, f))
            s.synced_at = now
            _bump(run, "items_updated")
        else:
            _bump(run, "items_unchanged")
    session.commit()


def _norm(v):
    """Normaliza datetimes para UTC sem fuso, para comparar valores vindos do banco (SQLite devolve
    sem fuso, PostgreSQL com fuso) com os recém-lidos da API."""
    if isinstance(v, datetime):
        if v.tzinfo is not None:
            v = v.astimezone(timezone.utc)
        return v.replace(tzinfo=None)
    return v


def sync_catalog(session: Session, client: IpeadataClient, run: Run, max_series: int | None) -> dict:
    from sqlalchemy import func
    previous = session.scalar(select(func.count()).select_from(StatSeries)) or 0  # estimativa do total
    tick(session, run, 2, "Lendo os temas")
    result = sync_themes(session, client, run)
    pages, read = 0, 0
    tick(session, run, 5, "Lendo o catálogo de séries (página 1)")
    for page in client.series_pages(max_series=max_series):
        _upsert_series_page(session, page, run)
        pages += 1
        read += len(page)
        pct = 5 + 93 * min(0.99, read / previous) if previous else None  # sem estimativa: indeterminado
        if pct is None:
            run.progress = None  # total desconhecido: barra indeterminada
        tick(session, run, pct, f"Catálogo: {read} séries lidas (página {pages})")
    result.update({"catalog_pages": pages, "duplicate_rows_between_pages": client.duplicate_rows})
    if client.duplicate_rows:
        result["warning"] = ("Registros repetidos entre páginas: a ordem do servidor pode ser instável; "
                             "alguns itens podem ter sido pulados. Execute a sincronização novamente.")
    return result


def _select_series(session: Session, params: dict) -> list[StatSeries]:
    codes = params.get("series_codes") or []
    if codes:
        found = {s.code: s for s in session.scalars(select(StatSeries).where(StatSeries.code.in_(codes)))}
        return [found[c] for c in codes if c in found]
    themes = set(params.get("theme_codes") or [])
    if not themes:
        return []
    allt = {t.code: t.parent_code for t in session.scalars(select(Theme))}
    grew = True
    while grew:  # inclui subtemas conhecidos
        grew = False
        for code, parent in allt.items():
            if parent in themes and code not in themes:
                themes.add(code)
                grew = True
    return list(session.scalars(select(StatSeries).where(StatSeries.theme_code.in_(themes))
                                .order_by(StatSeries.code)))


def sync_series_values(session: Session, client: IpeadataClient, run: Run, series: StatSeries) -> None:
    points, skipped = client.values(series.code)
    existing = {(v.ref_date, v.territory_level, v.territory_code): v for v in session.scalars(
        select(SeriesValue).where(SeriesValue.series_code == series.code))}
    revised = []
    for p in points:
        run.items_found = (run.items_found or 0) + 1
        key = (p.ref_date, p.territory_level, p.territory_code)
        cur = existing.get(key)
        if cur is None:
            session.add(SeriesValue(series_code=series.code, ref_date=p.ref_date, value=p.value,
                                    territory_level=p.territory_level, territory_code=p.territory_code))
            _bump(run, "items_new")
        elif cur.value != p.value:
            if len(revised) < 20:
                revised.append({"series": series.code, "date": p.ref_date.isoformat(),
                                "old": cur.value, "new": p.value})
            cur.value = p.value
            _bump(run, "items_updated")
        else:
            _bump(run, "items_unchanged")
    if skipped:
        add_error(run, series.code, f"{skipped} ponto(s) descartado(s): data/valor inválido")
    series.values_synced_at = utcnow()
    series.values_provider_updated_at = series.provider_updated_at
    series.values_count = len(points)
    session.commit()
    if revised:
        res = run.result or {}
        res["revised_values_examples"] = (res.get("revised_values_examples") or []) + revised
        run.result = res


def run_ipeadata(session: Session, run: Run, fetcher: SafeFetcher) -> None:
    params = run.params or {}
    client = IpeadataClient(fetcher)
    scope = params.get("scope", "catalogo")
    if scope == "catalogo":
        # falhas propagam: execute_run registra o erro; páginas já processadas ficam salvas
        run.result = sync_catalog(session, client, run, params.get("max_series"))
        return
    # scope == "valores"
    targets = _select_series(session, params)
    requested = params.get("series_codes") or []
    for c in requested:
        if c not in {s.code for s in targets}:
            add_error(run, c, "série não encontrada no catálogo local; rode a sincronização do catálogo antes")
    if params.get("only_stale", True):
        before = len(targets)
        targets = [s for s in targets if s.values_synced_at is None
                   or _norm(s.values_provider_updated_at) != _norm(s.provider_updated_at)]
        skipped_fresh = before - len(targets)
    else:
        skipped_fresh = 0
    cap = int(params.get("max_series", 50))
    selected, deferred = targets[:cap], max(0, len(targets) - cap)
    done = 0
    for idx, s in enumerate(selected):
        tick(session, run, 100 * idx / max(1, len(selected)), f"Valores {idx + 1}/{len(selected)}: {s.code}")
        try:
            sync_series_values(session, client, run, s)
            done += 1
        except IpeadataError as e:
            session.rollback()
            add_error(run, s.code, e)
    base = run.result or {}
    run.result = {**base, "series_synced": done, "series_skipped_up_to_date": skipped_fresh,
                  "series_deferred_by_limit": deferred}
    session.commit()
