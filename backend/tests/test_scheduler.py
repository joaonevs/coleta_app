from datetime import timedelta
from app.db.base import utcnow
from app.models import Run, Source
from app.services.collection import find_due_sources
from app.services.runs import recover_interrupted
from app.workers.scheduler import tick
from tests.conftest import AUTH, RSS, ARTICLE


def add_src(db, url, **kw):
    s = Source(name=url, url=url, domain="gov.example", source_type="rss", **kw)
    db.add(s); db.commit(); return s


def test_due_logic_and_backoff(db):
    now = utcnow()
    never = add_src(db, "https://gov.example/a")
    fresh = add_src(db, "https://gov.example/b", last_collected_at=now - timedelta(minutes=10))
    old = add_src(db, "https://gov.example/c", last_collected_at=now - timedelta(hours=7))
    inactive = add_src(db, "https://gov.example/d", active=False)
    failing = add_src(db, "https://gov.example/e", last_attempt_at=now - timedelta(minutes=30), consecutive_failures=3)
    ids = {s.id for s in find_due_sources(db, now)}
    assert ids == {never.id, old.id}  # 'failing' ainda em recuo (6h * 8 > 30min)
    assert fresh.id not in ids and inactive.id not in ids and failing.id not in ids


def test_tick_runs_collection_without_manual_trigger(app, web, db):
    web.add("https://gov.example/feed.xml", RSS, ctype="application/rss+xml")
    web.add("https://gov.example/n/1?utm_source=x", ARTICLE)
    web.add("https://gov.example/n/2", ARTICLE.replace("Licitação", "Outro"))
    add_src(db, "https://gov.example/feed.xml")
    assert tick(app.state.session_factory, app.state.fetcher_factory) == 1
    db.expire_all()
    run = db.query(Run).one()
    assert run.status == "concluida" and run.params["origin"] == "agendador" and run.items_new == 2
    assert tick(app.state.session_factory, app.state.fetcher_factory) == 0  # não vence de novo


def test_recover_interrupted_runs(db):
    db.add(Run(kind="coleta", status="executando", created_at=utcnow())); db.commit()
    assert recover_interrupted(db) == 1
    assert db.query(Run).one().status == "interrompida"
