from tests.conftest import AUTH

TXT = "Conteúdo da página com texto suficiente para a extração funcionar adequadamente. " * 3


def page(title, *links):
    anchors = "".join(f'<a href="{l}">link</a>' for l in links)
    return f"<html><head><title>{title}</title></head><body><article><h1>{title}</h1><p>{TXT}{title}</p>{anchors}</article></body></html>"


def add_site(web):
    web.add("https://site.example/", page("Inicio", "/a", "/b", "/a#topo", "https://outro.example/x",
            "/arquivo.pdf", "mailto:x@y.z", "javascript:void(0)", "http://www.site.example/c"))
    web.add("https://site.example/a", page("A", "/a/profunda"))
    web.add("https://site.example/b", page("B"))
    web.add("https://site.example/c", page("C"))
    web.add("http://www.site.example/c", page("C"))  # mesmo site, variante com www
    web.add("https://site.example/a/profunda", page("Profunda"))
    web.add("https://outro.example/x", page("Externa"))


def make(client, **crawl):
    body = {"name": "Site", "url": "https://site.example/", "source_type": "html"}
    if crawl is not None:
        body["crawl"] = crawl
    return client.post("/api/v1/sources", headers=AUTH, json=body)


def run(client):
    r = client.post("/api/v1/collection/run", headers=AUTH, json={}).json()
    return client.get(f"/api/v1/runs/{r['id']}").json()


def titles(client):
    return sorted(d["title"] for d in client.get("/api/v1/documents?limit=200").json()["items"])


def test_without_crawl_only_start_page(client, web):
    add_site(web)
    client.post("/api/v1/sources", headers=AUTH, json={"name": "Site", "url": "https://site.example/", "source_type": "html"})
    run(client)
    assert titles(client) == ["Inicio"]


def test_crawl_depth_1_follows_internal_links_only(client, web):
    add_site(web)
    assert make(client, max_depth=1).status_code == 201
    r = run(client)
    assert r["status"] == "concluida" and r["items_new"] == 4
    assert titles(client) == ["A", "B", "C", "Inicio"]  # C: www.site.example conta como o mesmo site
    assert not any("outro.example" in c for c in web.calls)  # externo nunca é requisitado
    assert not any(c.endswith(".pdf") for c in web.calls)
    assert not any("profunda" in c for c in web.calls)  # profundidade 2 não alcançada


def test_crawl_depth_2_and_depth_0(client, web):
    add_site(web)
    make(client, max_depth=2)
    run(client)
    assert "Profunda" in titles(client)


def test_depth_0_is_start_page_only(client, web):
    add_site(web)
    make(client, max_depth=0)
    run(client)
    assert titles(client) == ["Inicio"]


def test_max_pages_cap(client, web):
    add_site(web)
    make(client, max_depth=3, max_pages=2)
    r = run(client)
    assert r["items_new"] == 2


def test_path_prefix(client, web):
    add_site(web)
    make(client, max_depth=2, path_prefix="/a")
    run(client)
    assert titles(client) == ["A", "Inicio", "Profunda"]


def test_robots_txt_is_respected(client, web):
    add_site(web)
    web.add("https://site.example/robots.txt", "User-agent: *\nDisallow: /b\n", ctype="text/plain")
    make(client, max_depth=1)
    r = run(client)
    assert "B" not in titles(client) and "A" in titles(client)
    assert not any(c == "https://site.example/b" for c in web.calls)
    assert "robots" in str(r["errors"])


def test_robots_server_error_blocks_crawl_entirely(client, web):
    add_site(web)
    web.add("https://site.example/robots.txt", status=503)
    make(client, max_depth=1)
    r = run(client)
    assert titles(client) == [] and r["items_failed"] == 1
    assert "robots" in str(r["errors"]).lower()


def test_failing_subpage_does_not_stop_crawl(client, web):
    add_site(web)
    web.add("https://site.example/a", status=404)
    make(client, max_depth=1)
    r = run(client)
    assert r["status"] == "concluida_com_erros" and r["items_failed"] == 1
    assert titles(client) == ["B", "C", "Inicio"]


def test_recrawl_is_idempotent(client, web):
    add_site(web)
    make(client, max_depth=1)
    run(client)
    r2 = run(client)
    assert r2["items_new"] == 0 and r2["items_unchanged"] == 4


def test_crawl_validation_and_patch(client, web):
    add_site(web)
    bad = client.post("/api/v1/sources", headers=AUTH, json={"name": "Feed", "url": "https://site.example/f.xml", "source_type": "rss", "crawl": {"max_depth": 1}})
    assert bad.status_code == 422
    assert client.post("/api/v1/sources", headers=AUTH, json={"name": "Site", "url": "https://site.example/", "source_type": "html", "crawl": {"max_depth": 99}}).status_code == 422
    s = make(client).json()  # crawl={} => defaults (profundidade 1, 20 páginas)
    assert s["meta"]["crawl"]["max_depth"] == 1
    p = client.patch(f"/api/v1/sources/{s['id']}", headers=AUTH, json={"crawl": None}).json()
    assert not (p["meta"] or {}).get("crawl")
    p = client.patch(f"/api/v1/sources/{s['id']}", headers=AUTH, json={"crawl": {"max_depth": 2, "max_pages": 5}}).json()
    assert p["meta"]["crawl"] == {"max_depth": 2, "max_pages": 5, "path_prefix": None,
                                  "allowed_domains": [], "scan_scripts": False}


def test_crawl_never_reaches_private_hosts(client, web):
    web.add("https://site.example/", page("Inicio", "http://internal.test/admin", "http://127.0.0.1/x"))
    make(client, max_depth=1)
    run(client)
    assert not any("internal.test" in c or "127.0.0.1" in c for c in web.calls)
    assert titles(client) == ["Inicio"]


# ---------- redirecionamentos, frames, menus em JS e domínios permitidos ----------
def raw_html(body, head=""):
    return f"<html><head><title>T</title>{head}</head><body><p>{TXT}</p>{body}</body></html>"


def test_http_redirect_same_site_is_followed_and_read(client, web):
    web.add("https://site.example/", page("Inicio", "/velho"))
    web.add("https://site.example/velho", status=301, headers={"location": "/novo"})
    web.add("https://site.example/novo", page("Novo"))
    make(client, max_depth=1)
    run(client)
    assert titles(client) == ["Inicio", "Novo"]
    novo = next(d for d in client.get("/api/v1/documents").json()["items"] if d["title"] == "Novo")
    meta = client.get(f"/api/v1/documents/{novo['id']}").json()["meta"]
    assert meta["redirected_from"] == "https://site.example/velho"


def test_two_links_to_same_final_page_read_once(client, web):
    web.add("https://site.example/", page("Inicio", "/x", "/y"))
    web.add("https://site.example/x", status=302, headers={"location": "/destino"})
    web.add("https://site.example/y", status=302, headers={"location": "/destino"})
    web.add("https://site.example/destino", page("Destino"))
    make(client, max_depth=1)
    r = run(client)
    assert titles(client) == ["Destino", "Inicio"] and r["items_new"] == 2


def test_offsite_redirect_blocked_before_request(client, web):
    web.add("https://site.example/", page("Inicio", "/sai"))
    web.add("https://site.example/sai", status=302, headers={"location": "https://externo.example/p"})
    web.add("https://externo.example/p", page("Externo"))
    make(client, max_depth=1)
    r = run(client)
    assert titles(client) == ["Inicio"]
    assert "fora dos domínios permitidos" in str(r["errors"])
    assert not any("externo.example" in c for c in web.calls)  # nem sequer requisitado


def test_allowed_domains_permits_cross_domain_links_and_redirects(client, web):
    web.add("https://site.example/", page("Inicio", "https://dados.parceiro.example/p1", "/sai"))
    web.add("https://dados.parceiro.example/p1", page("Parceiro1"))   # subdomínio de parceiro.example
    web.add("https://site.example/sai", status=302, headers={"location": "https://www.parceiro.example/p2"})
    web.add("https://www.parceiro.example/p2", page("Parceiro2"))
    make(client, max_depth=1, allowed_domains=["parceiro.example"])
    r = run(client)
    assert titles(client) == ["Inicio", "Parceiro1", "Parceiro2"] and r["status"] == "concluida"


def test_allowed_domains_validation(client):
    body = {"name": "Site", "url": "https://site.example/", "source_type": "html"}
    assert client.post("/api/v1/sources", headers=AUTH, json={**body, "crawl": {"allowed_domains": ["http://x.com/a"]}}).status_code == 422
    assert client.post("/api/v1/sources", headers=AUTH, json={**body, "crawl": {"allowed_domains": ["localhost"]}}).status_code == 422
    ok = client.post("/api/v1/sources", headers=AUTH, json={**body, "crawl": {"allowed_domains": ["WWW.Ipea.gov.br"]}})
    assert ok.json()["meta"]["crawl"]["allowed_domains"] == ["ipea.gov.br"]


def test_meta_refresh_frames_and_js_redirects_are_followed(client, web):
    web.add("https://site.example/", raw_html(
        '<iframe src="/quadro"></iframe><frame src="/frame">',
        head='<meta http-equiv="refresh" content="0; url=/refresh">'
             '<script>function go(){ window.location.href = "/js-go"; }</script>'))
    for p in ("quadro", "frame", "refresh", "js-go"):
        web.add(f"https://site.example/{p}", page(p.upper()))
    make(client, max_depth=1)
    run(client)
    assert titles(client) == ["FRAME", "JS-GO", "QUADRO", "REFRESH", "T"]


def test_script_menu_urls_only_found_with_scan_scripts(client, web):
    menu = '<script>var menu = [["Câmbio","/temas/cambio.aspx"],["Emprego","/temas/emprego.aspx?id=3"]];</script>'
    web.add("https://site.example/", raw_html(menu))
    web.add("https://site.example/temas/cambio.aspx", page("Cambio"))
    web.add("https://site.example/temas/emprego.aspx?id=3", page("Emprego"))
    make(client, max_depth=1)
    run(client)
    assert titles(client) == ["T"]  # padrão: menus em JS não são lidos
    client.patch("/api/v1/sources/1", headers=AUTH, json={"crawl": {"max_depth": 1, "scan_scripts": True}})
    run(client)
    assert titles(client) == ["Cambio", "Emprego", "T"]


def test_scripts_are_never_executed_only_read(client, web):
    web.add("https://site.example/", raw_html('<script>fetch("http://internal.test/steal")</script>'))
    make(client, max_depth=1, scan_scripts=True)
    run(client)
    assert not any("internal.test" in c for c in web.calls)
