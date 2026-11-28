"""Agendador interno: a cada tick cria execuções de coleta para fontes vencidas.
Sem n8n/Celery nesta versão; execuções rodam em threads e ficam registradas na tabela runs."""
import asyncio
import logging
from sqlalchemy.orm import sessionmaker
from app.services import runs as runsvc
from app.services.collection import find_due_sources, run_collection

log = logging.getLogger(__name__)


def tick(factory: sessionmaker, fetcher_factory) -> int:
    """Executa uma rodada. Retorna nº de fontes despachadas (síncrono, testável)."""
    with factory() as s:
        due = [src.id for src in find_due_sources(s)]
        if not due:
            return 0
        run, created = runsvc.create_run(s, "coleta", {"source_ids": sorted(due), "origin": "agendador"})
        run_id = run.id
    if created:
        runsvc.execute_run(factory, run_id, lambda sess, r: run_collection(sess, r, fetcher_factory()))
    return len(due)


async def scheduler_loop(factory: sessionmaker, fetcher_factory, tick_seconds: int) -> None:
    with factory() as s:
        n = runsvc.recover_interrupted(s)
        if n:
            log.warning("execuções interrompidas recuperadas", extra={"ctx": {"count": n}})
    while True:
        try:
            await asyncio.to_thread(tick, factory, fetcher_factory)
        except Exception:  # noqa: BLE001 - o laço nunca deve morrer
            log.exception("falha no tick do agendador")
        await asyncio.sleep(tick_seconds)
