import logging
from collections import deque
from datetime import timedelta
from urllib.parse import urlsplit
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.collectors.base import RawDocument
from app.collectors.html import HtmlCollector
from app.collectors.robots import RobotsCache
from app.collectors.rss import parse_feed
from app.collectors.normalize import normalize_url
from app.collectors.safe_fetch import FetchError, SafeFetcher, UnsafeURLError
from app.core.config import get_settings
from app.db.base import utcnow
from app.models import Run, Source
from app.services.ingest import ingest_document
from app.services.runs import add_error, tick

log = logging.getLogger(__name__)
_COUNTER = {"novo": "items_new", "atualizado": "items_updated", "inalterado": "items_unchanged"}


def _count(run: Run, action: str) -> None:
    attr = _COUNTER[action]
    setattr(run, attr, (getattr(run, attr) or 0) + 1)
    run.items_found = (run.items_found or 0) + 1


def enrich_with_full_text(raw: RawDocument, html: HtmlCollector) -> RawDocument:
    """Feeds costumam trazer só resumo. Tenta a página completa; em falha, mantém o resumo."""
    if raw.text and len(raw.text) >= 800:
        return raw
    try:
        page, _ = html.fetch_one(raw.url)
    except (FetchError, UnsafeURLError, ValueError) as e:
        raw.meta["full_text_error"] = str(e)[:200]
        return raw
    if page and page.text and len(page.text) > len(raw.text or ""):
        raw.text, raw.extraction_state = page.text, page.extraction_state
        raw.author = raw.author or page.author
        raw.published_at = raw.published_at or page.published_at
        raw.meta["full_text"] = True
    return raw


def _host(url_or_host: str) -> str:
    h = urlsplit(url_or_host).hostname if "://" in url_or_host else url_or_host
    return (h or "").lower().removeprefix("www.")


def crawl_site(run: Run, source: Source, html: HtmlCollector, fetcher: SafeFetcher,
               cfg: dict, progress=None) -> list[RawDocument]:
    """Busca em largura a partir da URL da fonte.

    Segue links do MESMO site (ignorando 'www.') e dos `allowed_domains` informados (que incluem
    subdomínios), até max_depth níveis e max_pages páginas, respeitando robots.txt. Redirecionamentos
    HTTP do mesmo site/domínios permitidos são seguidos e a página de destino é lida; redirecionamento
    para fora deles é bloqueado ANTES da requisição. Falha na página inicial propaga (a fonte falhou);
    falha em páginas internas é registrada e o rastreamento continua."""
    max_depth = int(cfg.get("max_depth", 1))
    max_pages = min(int(cfg.get("max_pages", 20)), get_settings().max_urls_per_run)
    prefix = cfg.get("path_prefix")
    scan_scripts = bool(cfg.get("scan_scripts", False))
    base = _host(source.url)
    extra = [_host(d) for d in (cfg.get("allowed_domains") or [])]

    def host_ok(host: str) -> bool:
        h = _host(host)
        return h == base or any(h == d or h.endswith("." + d) for d in extra)

    robots = RobotsCache(fetcher)
    start = normalize_url(source.url)
    queue, seen, final_seen, docs = deque([(start, 0)]), {start}, set(), []
    fetched = 0
    while queue and fetched < max_pages:
        url, depth = queue.popleft()
        if not robots.allowed(url):
            if depth == 0:
                raise FetchError("robots.txt não permite a coleta desta URL (ou não pôde ser lido).")
            add_error(run, url, "bloqueada por robots.txt")
            continue
        fetched += 1
        if progress:
            progress(fetched, max_pages, url)
        try:
            page, res = html.fetch_one(url, allow_host=host_ok, scan_scripts=scan_scripts)
        except (FetchError, UnsafeURLError, ValueError) as e:
            if depth == 0:
                raise
            add_error(run, url, e)
            continue
        if page is None:
            continue
        final = normalize_url(res.url)  # URL após redirecionamentos
        if final in final_seen:
            continue  # outro link já levou a esta mesma página
        final_seen.add(final)
        seen.add(final)
        page.meta["crawl_depth"] = depth
        if final != url:
            page.meta["redirected_from"] = url
        docs.append(page)
        if depth < max_depth:
            for link in page.links:
                if link in seen or not host_ok(urlsplit(link).hostname or ""):
                    continue
                if prefix and not urlsplit(link).path.startswith(prefix):
                    continue
                seen.add(link)
                queue.append((link, depth + 1))
    return docs


def collect_source(session: Session, run: Run, source: Source, fetcher: SafeFetcher, report=None) -> None:
    """`report(fração_da_fonte 0..1, rótulo)` é opcional e usado para o progresso em tempo real."""
    report = report or (lambda frac, label: None)
    s = get_settings()
    html = HtmlCollector(fetcher)
    source.last_attempt_at = utcnow()
    try:
        if source.source_type == "rss":
            report(0.03, "lendo o feed")
            res = fetcher.fetch(source.url)
            raws = parse_feed(res.content, s.max_items_per_feed)
            if (source.meta or {}).get("fetch_full_text", True):
                subset, enriched = raws[: s.max_urls_per_run], []
                for k, r in enumerate(subset):
                    report(0.05 + 0.65 * k / max(1, len(subset)), f"página {k + 1}/{len(subset)}")
                    enriched.append(enrich_with_full_text(r, html))
                raws = enriched
        elif source.source_type == "html":
            crawl = (source.meta or {}).get("crawl")
            if crawl:
                def on_page(fetched: int, planned: int, url: str) -> None:
                    report(0.05 + 0.65 * min(1.0, fetched / max(1, planned)), f"página {fetched}/{planned}: {url[:70]}")
                raws = crawl_site(run, source, html, fetcher, crawl, progress=on_page)
            else:
                report(0.1, "baixando a página")
                page, _ = html.fetch_one(source.url)
                raws = [page] if page else []
        else:
            raise FetchError(f"Tipo de fonte sem coletor nesta versão: {source.source_type}")
    except (FetchError, UnsafeURLError, ValueError) as e:
        source.consecutive_failures += 1
        add_error(run, source.url, e)
        log.warning("falha na coleta", extra={"ctx": {"source_id": source.id, "error": str(e)[:200]}})
        return
    total = len(raws)
    for i, raw in enumerate(raws):
        if i % 5 == 0:
            report(0.7 + 0.3 * i / max(1, total), f"gravando documentos {i + 1}/{total}")
        try:
            r = ingest_document(session, raw, source.id)
            _count(run, r.action)
        except Exception as e:  # noqa: BLE001 - um item ruim não derruba a fonte
            session.rollback()
            add_error(run, raw.url, e)
    source.last_collected_at = utcnow()
    source.consecutive_failures = 0
    session.commit()
    report(1.0, "fonte concluída")


def run_collection(session: Session, run: Run, fetcher: SafeFetcher) -> None:
    ids = (run.params or {}).get("source_ids")
    q = select(Source).where(Source.active.is_(True))
    if ids:
        q = q.where(Source.id.in_(ids))
    sources = list(session.scalars(q))
    n = len(sources)
    if n == 0:
        tick(session, run, 100, "Nenhuma fonte ativa para coletar")
    for i, src in enumerate(sources):
        def report(frac: float, label: str, _i: int = i, _src: Source = src) -> None:
            tick(session, run, (_i + frac) / n * 100, f"[{_i + 1}/{n}] {_src.name}: {label}")
        report(0.0, "iniciando")
        collect_source(session, run, src, fetcher, report)
        session.commit()
    run.result = {"sources_processed": n}
    if n == 0:
        run.result["note"] = "Nenhuma fonte ativa para coletar. Cadastre ou ative uma fonte."


def find_due_sources(session: Session, now=None) -> list[Source]:
    """Fontes ativas vencidas, com recuo progressivo após falhas consecutivas (máx. 24h)."""
    now = now or utcnow()
    due = []
    for src in session.scalars(select(Source).where(Source.active.is_(True))):
        if src.source_type not in ("rss", "html"):
            continue
        interval = timedelta(minutes=src.collect_interval_minutes)
        if src.consecutive_failures:
            interval = min(interval * (2 ** min(src.consecutive_failures, 6)), timedelta(hours=24))
        last = src.last_attempt_at or src.last_collected_at
        if last is not None and last.tzinfo is None:
            last = last.replace(tzinfo=now.tzinfo)
        if last is None or now - last >= interval:
            due.append(src)
    return due
