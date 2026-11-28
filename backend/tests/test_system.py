"""Progresso/cancelamento de execuções, gestão de fontes e pesquisas, estatísticas, acesso e interface."""
import httpx
import pytest
from fastapi.testclient import TestClient
from app.core.config import get_settings
from app.db.base import Base, utcnow
from app.main import create_app
from app.models import Document, Run, Source, StatSeries, Theme
from app.services import runs as runsvc
from app.services.collection import run_collection
from tests.conftest import ARTICLE, AUTH, RSS
from tests.test_crawl import add_site, make, page, run as run_crawl, titles


def start(client, **body):
    r = client.post("/api/v1/collection/run", headers=AUTH, json=body)
    return client.get(f"/api/v1/runs/{r.json()['id']}").json()


# ---------------- progresso ----------------
def test_run_finishes_with_100_percent_and_label(client, web):
    add_site(web)
    make(client, max_depth=1)
    r = run_crawl(client)
    assert r["status"] == "concluida" and r["progress"] == 100.0 and r["progress_label"] == "Concluída"


def test_progress_is_monotonic_and_reports_pages(client, web, monkeypatch):
    add_site(web)
    make(client, max_depth=1)
    seen = []
    real = runsvc.set_progress
    monkeypatch.setattr(runsvc, "set_progress", lambda s, r, pct=None, label=None: (seen.append((pct, label)), real(s, r, pct, label))[1])
    run_crawl(client)
    pcts = [p for p, _ in seen if p is not None]
    assert pcts == sorted(pcts) and 0 <= pcts[0] < 10 and pcts[-1] >= 99  # nunca recua
    labels = " ".join(l or "" for _, l in seen)
    assert "página 2/20" in labels and "gravando documentos" in labels and "[1/1] Site" in labels


def test_progress_with_two_sources_splits_the_bar(client, web, monkeypatch):
    web.add("https://a.example/", page("A")); web.add("https://b.example/", page("B"))
    for n, u in (("Aa", "https://a.example/"), ("Bb", "https://b.example/")):
        client.post("/api/v1/sources", headers=AUTH, json={"name": n, "url": u, "source_type": "html"})
    seen = []
    real = runsvc.set_progress
    monkeypatch.setattr(runsvc, "set_progress", lambda s, r, pct=None, label=None: (seen.append((pct, label)), real(s, r, pct, label))[1])
    start(client)
    first_half = [p for p, l in seen if l and l.startswith("[1/2]")]
    second_half = [p for p, l in seen if l and l.startswith("[2/2]")]
    assert max(first_half) <= 50.1 and min(second_half) >= 50.0


def test_run_without_sources_completes_at_100(client):
    r = start(client)
    assert r["status"] == "concluida" and r["progress"] == 100.0 and "Nenhuma fonte ativa" in r["result"]["note"]


# ---------------- cancelamento ----------------
def test_cancel_endpoint_validation_and_auth(client, web):
    add_site(web); make(client, max_depth=0)
    done = run_crawl(client)
    assert client.post(f"/api/v1/runs/{done['id']}/cancel", headers=AUTH).status_code == 409
    assert client.post(f"/api/v1/runs/{done['id']}/cancel").status_code == 401
    assert client.post("/api/v1/runs/999/cancel", headers=AUTH).status_code == 404


def test_cancel_before_start(app, db):
    run, _ = runsvc.create_run(db, "coleta", {})
    run.cancel_requested = True; db.commit()
    runsvc.execute_run(app.state.session_factory, run.id, lambda s, r: pytest.fail("não deveria executar"))
    db.expire_all()
    assert db.get(Run, run.id).status == "cancelada"


def test_cancel_in_the_middle_stops_and_keeps_label(app, web, db):
    add_site(web)
    db.add(Source(name="Site", url="https://site.example/", domain="site.example", source_type="html",
                  meta={"crawl": {"max_depth": 1, "max_pages": 20}}))
    db.commit()
    run, _ = runsvc.create_run(db, "coleta", {})
    orig, factory = web.handler, app.state.session_factory

    def hook(request):
        if str(request.url).endswith("/a"):  # o usuário clica "Cancelar" enquanto a 2ª página é baixada
            with factory() as s:
                s.get(Run, run.id).cancel_requested = True; s.commit()
        return orig(request)
    web.handler = hook
    runsvc.execute_run(factory, run.id, lambda s, r: run_collection(s, r, web.fetcher()))
    db.expire_all()
    r = db.get(Run, run.id)
    assert r.status == "cancelada" and r.progress_label == "Cancelada pelo usuário" and r.finished_at
    assert db.query(Document).count() == 0  # cancelou antes de gravar
    assert not any(c.endswith("/b") for c in web.calls)  # nem chegou a baixar as demais


def test_runs_filters_active_and_status(client, web, db):
    add_site(web); make(client, max_depth=0); run_crawl(client)
    runsvc.create_run(db, "coleta", {"x": 1})  # fica pendente
    assert client.get("/api/v1/runs?active=true").json()["total"] == 1
    assert client.get("/api/v1/runs?active=false").json()["total"] == 1
    assert client.get("/api/v1/runs?status=concluida").json()["total"] == 1


# ---------------- fontes ----------------
def test_documents_count_and_delete_rules(client, web):
    web.add("https://gov.example/feed.xml", RSS, ctype="application/rss+xml")
    web.add("https://gov.example/n/1?utm_source=x", ARTICLE)
    web.add("https://gov.example/n/2", "<html><body><p>" + "texto extenso para a extração. " * 8 + "</p></body></html>")
    s1 = client.post("/api/v1/sources", headers=AUTH, json={"name": "Gov", "url": "https://gov.example/feed.xml", "source_type": "rss"}).json()
    s2 = client.post("/api/v1/sources", headers=AUTH, json={"name": "Vazia", "url": "https://vazia.example/", "source_type": "html"}).json()
    start(client, source_ids=[s1["id"]])
    items = {x["name"]: x for x in client.get("/api/v1/sources").json()["items"]}
    assert items["Gov"]["documents_count"] == 2 and items["Vazia"]["documents_count"] == 0
    assert client.delete(f"/api/v1/sources/{s1['id']}", headers=AUTH).status_code == 409
    assert client.delete(f"/api/v1/sources/{s2['id']}").status_code == 401
    assert client.delete(f"/api/v1/sources/{s2['id']}", headers=AUTH).status_code == 204
    assert client.delete(f"/api/v1/sources/{s2['id']}", headers=AUTH).status_code == 404
    assert client.get("/api/v1/sources").json()["total"] == 1


# ---------------- pesquisas ----------------
def test_search_patch_and_delete(client):
    a = client.post("/api/v1/searches", headers=AUTH, json={"name": "Alfa", "terms": ["x"]}).json()
    client.post("/api/v1/searches", headers=AUTH, json={"name": "Beta", "terms": ["y"]})
    p = client.patch(f"/api/v1/searches/{a['id']}", headers=AUTH, json={"terms": [" licitação ", "pregão"], "monitoring": False, "interval_minutes": 60}).json()
    assert p["terms"] == ["licitação", "pregão"] and p["monitoring"] is False and p["interval_minutes"] == 60
    assert client.patch(f"/api/v1/searches/{a['id']}", headers=AUTH, json={"name": "Beta"}).status_code == 409
    assert client.patch(f"/api/v1/searches/{a['id']}", headers=AUTH, json={"terms": ["  "]}).status_code == 422
    assert client.patch("/api/v1/searches/99", headers=AUTH, json={"monitoring": True}).status_code == 404
    assert client.delete(f"/api/v1/searches/{a['id']}", headers=AUTH).status_code == 204
    assert len(client.get("/api/v1/searches").json()) == 1


# ---------------- documentos ----------------
def test_document_filters_and_version_text(client, db):
    now = utcnow()
    db.add_all([Document(title="Um", url="https://a.example/1", canonical_url="https://a.example/1", collected_at=now, text="aaa", extraction_state="ok"),
                Document(title="Dois", url="https://a.example/2", canonical_url="https://a.example/2", collected_at=now, text="bbb", extraction_state="vazio"),
                Document(title="Tres", url="https://a.example/3", canonical_url="https://a.example/3", collected_at=now, text="aaa", extraction_state="ok", duplicate_of_id=1)])
    db.commit()
    assert client.get("/api/v1/documents?extraction_state=vazio").json()["total"] == 1
    assert client.get("/api/v1/documents?hide_duplicates=true").json()["total"] == 2
    assert client.get("/api/v1/documents?collected_from=2999-01-01T00:00:00").json()["total"] == 0
    assert client.get("/api/v1/documents/1/versions/999").status_code == 404


def test_version_text_endpoint(client, web):
    web.add("https://s.example/", page("V1"))
    client.post("/api/v1/sources", headers=AUTH, json={"name": "Pag", "url": "https://s.example/", "source_type": "html"})
    start(client)
    web.add("https://s.example/", page("V2 alterada"))
    start(client)
    doc = client.get("/api/v1/documents").json()["items"][0]
    versions = client.get(f"/api/v1/documents/{doc['id']}").json()["versions"]
    assert len(versions) == 2
    old = client.get(f"/api/v1/documents/{doc['id']}/versions/{versions[0]['id']}").json()
    assert "V1" in old["text"] and "V2" not in old["text"]
    assert client.get(f"/api/v1/documents/9999/versions/{versions[0]['id']}").status_code == 404


def test_themes_include_series_count(client, db):
    db.add_all([Theme(code=1, parent_code=None, name="Raiz", synced_at=utcnow()), Theme(code=2, parent_code=77, name="Filho", synced_at=utcnow()),
                StatSeries(code="S1", theme_code=1, synced_at=utcnow()), StatSeries(code="S2", theme_code=1, synced_at=utcnow())])
    db.commit()
    th = {t["code"]: t for t in client.get("/api/v1/ipeadata/themes").json()}
    assert th[1]["series_count"] == 2 and th[2]["series_count"] == 0 and th[2]["parent_known"] is False


# ---------------- estatísticas / configuração / acesso ----------------
def test_stats_overview(client, web, db):
    add_site(web); make(client, max_depth=1); run_crawl(client)
    j = client.get("/api/v1/stats/overview").json()
    t = j["totals"]
    assert t["documents"] == 4 and t["sources"] == 1 and t["sources_active"] == 1 and t["runs_active"] == 0
    assert len(j["documents_by_day"]) == 14 and j["documents_by_day"][-1]["count"] == 4
    assert sum(d["count"] for d in j["documents_by_day"]) == 4
    assert j["recent_runs"][0]["status"] == "concluida" and j["sources_by_validation"] == {"nao_validada": 1}


def test_public_config_and_auth_check(client):
    c = client.get("/api/v1/config/public").json()
    assert c["public_read"] is True and c["llm"] == {"configured": False, "provider": "none", "model": None}
    assert c["write_enabled"] is True and "key" not in str(c).lower().replace("write_enabled", "")
    assert client.get("/api/v1/auth/check").status_code == 401
    assert client.get("/api/v1/auth/check", headers={"X-API-Key": "errada"}).status_code == 401
    assert client.get("/api/v1/auth/check", headers=AUTH).json() == {"ok": True}


def test_private_read_mode_requires_key_everywhere_but_health_and_config(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "public_read", False)
    for url in ("/api/v1/sources", "/api/v1/runs", "/api/v1/documents", "/api/v1/stats/overview",
                "/api/v1/series", "/api/v1/ipeadata/themes", "/api/v1/claims", "/api/v1/reviews"):
        assert client.get(url).status_code == 401, url
        assert client.get(url, headers=AUTH).status_code == 200, url
    assert client.get("/health").status_code == 200 and client.get("/api/v1/config/public").status_code == 200


def test_security_headers(client):
    r = client.get("/api/v1/sources")
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"
    assert "default-src 'self'" in r.headers["content-security-policy"]
    assert "content-security-policy" not in client.get("/docs").headers  # o Swagger precisa de CDN


def test_ui_is_served_when_built_and_hint_otherwise(tmp_path, monkeypatch):
    import app.main as m
    empty = tmp_path / "vazia"; empty.mkdir()
    monkeypatch.setattr(m, "STATIC_DIR", empty)  # independe de a interface real estar compilada no projeto
    a = create_app("sqlite://", scheduler=False)
    with TestClient(a) as c:
        assert "Interface web não construída" in c.get("/").json()["message"]
    built = tmp_path / "ui"; built.mkdir()
    (built / "index.html").write_text("<html><body>UI-OK</body></html>")
    monkeypatch.setattr(m, "STATIC_DIR", built)
    b = create_app("sqlite://", scheduler=False)
    with TestClient(b) as c:
        assert "UI-OK" in c.get("/").text
        assert c.get("/health").status_code == 200 and c.get("/openapi.json").status_code == 200  # API não é escondida
        assert c.get("/api/v1/config/public").status_code == 200


def test_shipped_ui_bundle_is_served_with_its_assets():
    """A interface compilada que acompanha o projeto (backend/app/static) abre e seus arquivos existem."""
    import re
    import app.main as m
    if not (m.STATIC_DIR / "index.html").exists():
        pytest.skip("interface não compilada neste checkout")
    with TestClient(create_app("sqlite://", scheduler=False)) as c:
        html = c.get("/").text
        assets = re.findall(r'(?:src|href)="(/assets/[^"]+)"', html)
        assert assets and all(c.get(a).status_code == 200 for a in assets)
        assert "Inteligência Pública" in html and "content-security-policy" in {k.lower() for k in c.get("/").headers}
