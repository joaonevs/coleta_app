"""Ciclo de vida das execuções: criação idempotente, execução com registro de erros/tentativas."""
import logging
from typing import Callable
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker
from app.db.base import utcnow
from app.models import Run

log = logging.getLogger(__name__)
ACTIVE = ("pendente", "executando")


class RunCancelled(Exception):
    """O usuário pediu o cancelamento da execução."""


def set_progress(session: Session, run: Run, pct: float | None = None, label: str | None = None) -> None:
    """Atualiza e grava o progresso (0-100). pct=None mantém o valor atual."""
    if pct is not None:
        run.progress = round(max(0.0, min(100.0, pct)), 1)
    if label is not None:
        run.progress_label = label[:255]
    session.commit()


def tick(session: Session, run: Run, pct: float | None, label: str | None = None) -> None:
    """Ponto de controle de uma tarefa longa: checa cancelamento e grava o progresso."""
    check_cancel(session, run)
    set_progress(session, run, pct, label)


def check_cancel(session: Session, run: Run) -> None:
    session.refresh(run, attribute_names=["cancel_requested"])
    if run.cancel_requested:
        raise RunCancelled()


def create_run(session: Session, kind: str, params: dict | None = None) -> tuple[Run, bool]:
    """Retorna (run, criada). Se já houver execução ativa do mesmo tipo/parâmetros, reutiliza."""
    params = params or {}
    for r in session.scalars(select(Run).where(Run.kind == kind, Run.status.in_(ACTIVE))):
        if (r.params or {}) == params:
            return r, False
    run = Run(kind=kind, status="pendente", params=params, created_at=utcnow(), errors=[])
    session.add(run)
    session.commit()
    return run, True


def execute_run(factory: sessionmaker, run_id: int, work: Callable[[Session, Run], None]) -> None:
    """Executa `work` em sessão própria. Falhas ficam registradas no run, não propagam."""
    with factory() as session:
        run = session.get(Run, run_id)
        if run is None or run.status not in ACTIVE:
            return
        if run.cancel_requested:  # cancelada antes de começar
            run.status, run.finished_at, run.progress_label = "cancelada", utcnow(), "Cancelada antes de iniciar"
            session.commit()
            return
        run.status, run.started_at, run.attempts = "executando", utcnow(), (run.attempts or 0) + 1
        run.progress, run.progress_label = 0.0, "Iniciando…"
        session.commit()
        try:
            work(session, run)
            run.status = "concluida_com_erros" if (run.items_failed or 0) > 0 else "concluida"
            run.progress, run.progress_label = 100.0, "Concluída" if run.status == "concluida" else "Concluída com erros"
        except RunCancelled:
            session.rollback()
            run = session.get(Run, run_id)
            run.status, run.progress_label = "cancelada", "Cancelada pelo usuário"
        except Exception as e:  # noqa: BLE001 - registramos qualquer falha
            session.rollback()
            run = session.get(Run, run_id)
            run.status, run.progress_label = "falhou", "Falhou: " + str(e)[:200]
            run.errors = (run.errors or []) + [{"error": type(e).__name__, "detail": str(e)[:500]}]
            log.exception("run falhou", extra={"ctx": {"run_id": run_id, "kind": run.kind}})
        run.finished_at = utcnow()
        session.commit()


def add_error(run: Run, where: str, err: Exception | str) -> None:
    run.errors = (run.errors or []) + [{"where": where, "error": str(err)[:300]}]
    run.items_failed = (run.items_failed or 0) + 1


def recover_interrupted(session: Session) -> int:
    """Marca como 'interrompida' execuções que ficaram 'executando' após reinício."""
    n = 0
    for r in session.scalars(select(Run).where(Run.status == "executando")):
        r.status, r.finished_at = "interrompida", utcnow()
        r.errors = (r.errors or []) + [{"error": "interrompida por reinício do serviço"}]
        n += 1
    session.commit()
    return n
