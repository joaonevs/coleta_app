import httpx
from tests.conftest import ARTICLE, AUTH, RSS


def test_app_starts_and_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["database"] == "ok"
    assert client.get("/openapi.json").status_code == 200


def test_write_requires_api_key(client):
    body = {"name": "Gov", "url": "https://gov.example/feed.xml"}
    assert client.post("/api/v1/sources", json=body).status_code == 401
    assert client.post("/api/v1/sources", json=body, headers={"X-API-Key": "errada"}).status_code == 401
    assert client.get("/api/v1/sources").status_code == 200  # leitura é pública nesta versão


def test_write_blocked_when_server_has_no_key(client, monkeypatch):
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "api_key", "")
    assert client.post("/api/v1/sources", json={"name": "Gov", "url": "https://g.example/"},
                       headers=AUTH).status_code == 503


def test_input_validation(client):
    h = AUTH
    assert client.post("/api/v1/sources", json={"name": "G", "url": "https://g.example/"}, headers=h).status_code == 422
    assert client.post("/api/v1/sources", json={"name": "Gov", "url": "ftp://x.example"}, headers=h).status_code == 422
    assert client.post("/api/v1/sources", json={"name": "Gov", "url": "https://g.example/", "sphere": "x"}, headers=h).status_code == 422
    assert client.post("/api/v1/searches", json={"name": "Lic", "terms": []}, headers=h).status_code == 422
    assert client.post("/api/v1/searches", json={"name": "Lic", "terms": ["  "]}, headers=h).status_code == 422


def test_create_and_list_sources_and_searches(client):
    r = client.post("/api/v1/sources", headers=AUTH, json={
        "name": "Gov", "url": "HTTPS://Gov.Example/feed.xml/", "source_type": "rss", "sphere": "federal"})
    assert r.status_code == 201 and r.json()["url"] == "https://gov.example/feed.xml"
    assert client.post("/api/v1/sources", headers=AUTH, json={
        "name": "Gov2", "url": "https://gov.example/feed.xml"}).status_code == 409
    assert client.get("/api/v1/sources?sphere=federal").json()["total"] == 1
    s = client.post("/api/v1/searches", headers=AUTH, json={"name": "Licitações", "terms": ["licitação", "obras públicas"]})
    assert s.status_code == 201
    assert client.post("/api/v1/searches", headers=AUTH, json={"name": "Licitações", "terms": ["x"]}).status_code == 409
    assert len(client.get("/api/v1/searches").json()) == 1


def _setup_feed(client, web):
    web.add("https://gov.example/feed.xml", RSS, ctype="application/rss+xml")
    web.add("https://gov.example/n/1?utm_source=x", ARTICLE)  # link exato do feed
    web.add("https://gov.example/n/2", "<html><body><p>Resultados dos jogos de domingo, com várias partidas e placares interessantes para os leitores.</p></body></html>")
    return client.post("/api/v1/sources", headers=AUTH, json={
        "name": "Gov", "url": "https://gov.example/feed.xml", "source_type": "rss", "sphere": "federal"}).json()


def test_collection_end_to_end_and_repeat_is_idempotent(client, web):
    src = _setup_feed(client, web)
    r = client.post("/api/v1/collection/run", headers=AUTH, json={})
    assert r.status_code == 202
    run = client.get(f"/api/v1/runs/{r.json()['id']}").json()  # BackgroundTasks já executou
    assert run["status"] == "concluida" and run["items_new"] == 2 and run["items_failed"] == 0
    docs = client.get("/api/v1/documents").json()
    assert docs["total"] == 2
    d = next(x for x in docs["items"] if x["canonical_url"].endswith("/n/1"))
    assert d["published_at"] is not None and d["source_id"] == src["id"]
    detail = client.get(f"/api/v1/documents/{d['id']}").json()
    assert "R$ 2 milhões" in detail["text"] and len(detail["versions"]) == 1
    assert detail["meta"].get("full_text") is True and "propostas serão recebidas" in detail["text"]  # texto completo, não só o resumo
    # segunda coleta: nada novo
    r2 = client.post("/api/v1/collection/run", headers=AUTH, json={})
    run2 = client.get(f"/api/v1/runs/{r2.json()['id']}").json()
    assert run2["items_new"] == 0 and run2["items_unchanged"] == 2
    assert client.get("/api/v1/documents").json()["total"] == 2
    assert client.get("/api/v1/documents?q=licitação").json()["total"] == 1
    assert client.get("/api/v1/runs?kind=coleta").json()["total"] == 2
    assert client.get("/api/v1/documents/9999").status_code == 404


def test_content_change_creates_new_version(client, web):
    _setup_feed(client, web)
    client.post("/api/v1/collection/run", headers=AUTH, json={})
    web.add("https://gov.example/n/1?utm_source=x", ARTICLE.replace("R$ 2 milhões", "R$ 3 milhões"))
    r = client.post("/api/v1/collection/run", headers=AUTH, json={}).json()
    assert client.get(f"/api/v1/runs/{r['id']}").json()["items_updated"] == 1
    d = client.get("/api/v1/documents?q=3 milhões").json()["items"][0]
    assert len(client.get(f"/api/v1/documents/{d['id']}").json()["versions"]) == 2


def test_failing_source_does_not_stop_others(client, web):
    _setup_feed(client, web)
    web.fail("https://down.example/feed.xml", httpx.ConnectError("sem rota"))
    client.post("/api/v1/sources", headers=AUTH, json={"name": "Caida", "url": "https://down.example/feed.xml", "source_type": "rss"})
    r = client.post("/api/v1/collection/run", headers=AUTH, json={}).json()
    run = client.get(f"/api/v1/runs/{r['id']}").json()
    assert run["status"] == "concluida_com_erros" and run["items_new"] == 2 and run["items_failed"] == 1
    bad = next(s for s in client.get("/api/v1/sources").json()["items"] if s["name"] == "Caida")
    assert bad["consecutive_failures"] == 1


def test_private_source_blocked_by_collector(client, web):
    client.post("/api/v1/sources", headers=AUTH, json={"name": "Interna", "url": "http://internal.test/feed", "source_type": "rss"})
    r = client.post("/api/v1/collection/run", headers=AUTH, json={}).json()
    run = client.get(f"/api/v1/runs/{r['id']}").json()
    assert run["items_failed"] == 1 and "bloqueado" in str(run["errors"]).lower()
    assert not any("internal.test" in c for c in web.calls)


def test_duplicate_active_run_is_reused(client, app):
    from app.services.runs import create_run
    with app.state.session_factory() as s:
        a, c1 = create_run(s, "coleta", {})
        b, c2 = create_run(s, "coleta", {})
    assert a.id == b.id and c1 and not c2


def test_discovery_finds_matching_items_and_registers_candidate_sources(client, web):
    _setup_feed(client, web)
    s = client.post("/api/v1/searches", headers=AUTH, json={"name": "Licitações", "terms": ["licitação"]}).json()
    r = client.post("/api/v1/discovery/run", headers=AUTH, json={"search_id": s["id"]})
    assert r.status_code == 202
    run = client.get(f"/api/v1/runs/{r.json()['id']}").json()
    assert run["status"] == "concluida" and run["items_new"] == 1  # só o item que casa
    assert run["result"]["candidates"] == 1
    assert client.get("/api/v1/documents").json()["total"] == 1
    assert client.post("/api/v1/discovery/run", headers=AUTH, json={}).status_code == 422
    assert client.post("/api/v1/discovery/run", headers=AUTH, json={"search_id": 999}).status_code == 404


def test_validate_source(client, web):
    src = _setup_feed(client, web)
    out = client.post(f"/api/v1/sources/{src['id']}/validate", headers=AUTH).json()
    assert out["validation_status"] == "validada" and out["source_type"] == "rss"
    bad = client.post("/api/v1/sources", headers=AUTH, json={"name": "Nada", "url": "https://gov.example/nada"}).json()
    assert client.post(f"/api/v1/sources/{bad['id']}/validate", headers=AUTH).json()["validation_status"] == "invalida"
