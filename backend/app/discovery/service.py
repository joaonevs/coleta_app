"""Descoberta a partir de fontes já registradas (feeds RSS/Atom) e de links encontrados.

Provedores de busca na web (APIs com chave) NÃO estão implementados nesta etapa; a interface
`DiscoveryProvider` permite acrescentá-los sem alterar o restante.
"""
import logging
from typing import Protocol
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.collectors.base import RawDocument
from app.collectors.html import HtmlCollector
from app.collectors.normalize import domain_of, normalize_url
from app.collectors.rss import parse_feed
from app.collectors.safe_fetch import FetchError, SafeFetcher, UnsafeURLError
from app.core.config import get_settings
from app.discovery.matching import matched_terms
from app.models import Run, Search, Source
from app.services.collection import _count, enrich_with_full_text
from app.services.ingest import ingest_document
from app.services.runs import add_error, tick

log = logging.getLogger(__name__)


class DiscoveryProvider(Protocol):
    name: str

    def discover(self, terms: list[str], fetcher: SafeFetcher, progress=None) -> list[RawDocument]: ...


class RegisteredFeedsProvider:
    """Consulta os feeds das fontes ativas e mantém apenas itens que casam com os termos."""
    name = "feeds_registrados"

    def __init__(self, session: Session):
        self.session = session
        self.errors: list[tuple[str, str]] = []

    def discover(self, terms: list[str], fetcher: SafeFetcher, progress=None) -> list[RawDocument]:
        found: list[RawDocument] = []
        feeds = list(self.session.scalars(select(Source).where(Source.active.is_(True),
                                                              Source.source_type == "rss")))
        for idx, src in enumerate(feeds):
            if progress:
                progress(idx / max(1, len(feeds)), f"lendo feed {idx + 1}/{len(feeds)}: {src.name}")
            try:
                res = fetcher.fetch(src.url)
                for raw in parse_feed(res.content, get_settings().max_items_per_feed):
                    hits = matched_terms(f"{raw.title or ''} {raw.text or ''}", terms)
                    if hits:
                        raw.meta.update({"matched_terms": hits, "discovered_via": src.url})
                        raw.meta["_source_id"] = src.id
                        found.append(raw)
            except (FetchError, UnsafeURLError, ValueError) as e:
                self.errors.append((src.url, str(e)))
        return found


def register_candidate_source(session: Session, url: str) -> Source | None:
    """Registra o domínio de uma URL descoberta como fonte candidata (inativa até validação)."""
    dom = domain_of(url)
    if not dom:
        return None
    if session.scalar(select(Source).where(Source.domain == dom)):
        return None
    root = f"{url.split('://')[0]}://{dom}/"
    if session.scalar(select(Source).where(Source.url == root)):
        return None
    src = Source(name=dom, url=root, domain=dom, source_type="html", sphere="outra",
                 validation_status="candidata", active=False,
                 validation_note="Descoberta automática; requer validação antes de coleta contínua.")
    session.add(src)
    session.flush()
    return src


def run_discovery(session: Session, run: Run, fetcher: SafeFetcher) -> None:
    params = run.params or {}
    terms = list(params.get("terms") or [])
    if params.get("search_id"):
        search = session.get(Search, params["search_id"])
        if search:
            terms = terms or list(search.terms)
            search.last_run_at = run.started_at
    if not terms:
        raise ValueError("Nenhum termo de busca informado.")

    provider = RegisteredFeedsProvider(session)
    html = HtmlCollector(fetcher)
    tick(session, run, 1, "Procurando nos feeds das fontes ativas")
    candidates = provider.discover(terms, fetcher, progress=lambda f, l: tick(session, run, 2 + 38 * f, l))
    for src_url, err in provider.errors:
        add_error(run, src_url, err)

    new_sources = 0
    batch = candidates[: get_settings().max_urls_per_run]
    for i, raw in enumerate(batch):
        tick(session, run, 40 + 60 * i / max(1, len(batch)), f"lendo e gravando {i + 1}/{len(batch)}")
        sid = raw.meta.pop("_source_id", None)
        try:
            raw = enrich_with_full_text(raw, html)
            r = ingest_document(session, raw, sid, extra_meta={"search_id": params.get("search_id")})
            _count(run, r.action)
            if register_candidate_source(session, raw.url):
                new_sources += 1
            session.commit()
        except Exception as e:  # noqa: BLE001
            session.rollback()
            add_error(run, raw.url, e)
    run.result = {"terms": terms, "candidates": len(candidates), "new_candidate_sources": new_sources,
                  "provider": provider.name,
                  "note": "Somente feeds de fontes registradas foram consultados."}
    session.commit()


def validate_source(session: Session, source: Source, fetcher: SafeFetcher) -> Source:
    """Validação OPERACIONAL: acessibilidade e formato. Não atesta veracidade do conteúdo."""
    from app.db.base import utcnow
    try:
        res = fetcher.fetch(source.url)
        ctype = (res.content_type or "").lower()
        is_feed = False
        if "xml" in ctype or "rss" in ctype or "atom" in ctype or res.content[:200].lstrip().startswith(b"<?xml"):
            try:
                is_feed = bool(parse_feed(res.content, 1))
            except ValueError:
                is_feed = False
        source.source_type = "rss" if is_feed else ("html" if "html" in ctype else source.source_type)
        source.validation_status = "validada"
        source.validation_note = f"Acessível (HTTP {res.status_code}); formato detectado: {source.source_type}."
        source.consecutive_failures = 0
    except (FetchError, UnsafeURLError) as e:
        source.validation_status = "invalida"
        source.validation_note = f"Falha na validação: {str(e)[:300]}"
    source.meta = {**(source.meta or {}), "last_validated_at": utcnow().isoformat()}
    session.commit()
    return source
