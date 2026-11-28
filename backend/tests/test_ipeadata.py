"""Testes do conector Ipeadata. Fixtures = amostras REAIS da API (Temas completo, 5 séries do
catálogo, 15 pontos de PRECOS12_IPCA12). Comportamentos de paginação não validados contra o
servidor real são simulados aqui."""
import json
from pathlib import Path
from urllib.parse import unquote
import httpx
import pytest
from fastapi.testclient import TestClient
from app.collectors.ipeadata import (IpeadataClient, IpeadataError, parse_series, parse_themes,
                                     parse_values)
from app.collectors.safe_fetch import SafeFetcher
from app.db.base import Base
from app.main import create_app
from tests.conftest import AUTH, FakeWeb, public_resolver

FIX = Path(__file__).parent / "fixtures" / "ipeadata"
load = lambda n: json.loads((FIX / n).read_text(encoding="utf-8"))
BASE = "https://www.ipeadata.gov.br/api/odata4"


class IpeaWeb(FakeWeb):
    """Servidor OData simulado, configurável para os comportamentos de paginação."""
    def __init__(self):
        super().__init__()
        self.temas = load("temas.json")
        self.catalog = list(load("metadados_5.json")["value"])
        self.values = {"PRECOS12_IPCA12": load("valores_PRECOS12_IPCA12.json")["value"]}
        self.page_cap = None        # servidor limita o tamanho da página
        self.ignore_skip = False    # servidor ignora $skip
        self.reject_orderby = False
        self.reject_status = 400    # o servidor real responde com erro genérico (possivelmente 5xx)
        self.unstable_order = False
        self.next_link = False
        self.metadata_calls = []

    def handler(self, request: httpx.Request):
        self.calls.append(str(request.url))
        self.timeouts = getattr(self, "timeouts", []) + [request.extensions["timeout"]["read"]]
        path, q = unquote(request.url.path), dict(request.url.params)
        if path.endswith("/Temas"):
            return httpx.Response(200, json=self.temas)
        if path.endswith("/Metadados"):
            self.metadata_calls.append(q)
            if self.reject_orderby and "$orderby" in q:
                return httpx.Response(self.reject_status, json={"error": {"code": "", "message": "An error has occurred."}})
            top, skip = int(q.get("$top", 10**9)), 0 if self.ignore_skip else int(q.get("$skip", 0))
            n = min(top, self.page_cap or top)
            rows = self.catalog[skip: skip + n]
            if self.unstable_order and skip > 0:
                rows = self.catalog[skip - 1: skip - 1 + n]  # página sobrepõe a anterior
            body = {"@odata.context": f"{BASE}/$metadata#Metadados", "value": rows}
            if self.next_link and skip + n < len(self.catalog):
                body["@odata.nextLink"] = f"{BASE}/Metadados?$top={top}&$skip={skip + n}"
            return httpx.Response(200, json=body)
        if "ValoresSerie" in path:
            code = path.split("SERCODIGO='")[1].rstrip("')")
            if code in self.values:
                return httpx.Response(200, json={"@odata.context": "x", "value": self.values[code]})
            return httpx.Response(404, json={"error": "série inexistente"})
        return httpx.Response(404)


def row(code, theme=1, updated="2026-06-16T17:02:02.603-03:00", name=None):
    r = dict(load("metadados_5.json")["value"][0])
    r.update(SERCODIGO=code, SERNOME=name or f"Série {code}", TEMCODIGO=theme, SERATUALIZACAO=updated)
    return r


@pytest.fixture
def ipea():
    return IpeaWeb()


@pytest.fixture
def ic(ipea):
    app = create_app("sqlite://", fetcher_factory=ipea.fetcher, scheduler=False)
    Base.metadata.create_all(app.state.engine)
    with TestClient(app) as c:
        yield c


def sync(c, **body):
    r = c.post("/api/v1/ipeadata/sync", headers=AUTH, json=body)
    assert r.status_code == 202, r.text
    return c.get(f"/api/v1/runs/{r.json()['id']}").json()


# ---------------- parsing com amostras reais ----------------
def test_parse_themes_real_sample_and_hierarchy():
    th = parse_themes(load("temas.json"))
    assert len(th) == 65 and all(t.name for t in th)
    roots = [t for t in th if t.parent_code is None]
    assert len(roots) == 27 and {"Câmbio", "Balanço de pagamentos", "Comércio exterior"} <= {t.name for t in roots}
    listed = {t.code for t in th}
    missing = {t.parent_code for t in th if t.parent_code is not None and t.parent_code not in listed}
    assert missing == {37, 18, 38, 29, 31, 40, 41}  # pais que a API referencia mas não lista


def test_parse_series_real_sample_strips_html_and_parses_dates():
    ss = parse_series(load("metadados_5.json"))
    assert len(ss) == 5 and ss[0].code == "ABATE_ABPEAV" and ss[0].is_numeric is True
    assert ss[0].provider_updated_at.year == 2026 and ss[0].provider_updated_at.tzinfo is not None
    assert ss[0].theme_code == 1 and ss[0].unit == "Tonelada" and ss[0].multiplier == "mil"
    assert "<a" not in ss[0].comment and "CNAE 2.0 - Notas Explicativas" in ss[0].comment


def test_parse_values_keeps_pre_1990_literal_dates_and_territory_blank():
    pts, skipped = parse_values(load("valores_PRECOS12_IPCA12.json"))
    assert skipped == 0 and len(pts) == 15
    assert pts[0].ref_date.isoformat() == "1979-12-01"  # regressão: parse_date descartaria < 1990
    assert pts[3].ref_date.isoformat() == "1980-03-01"   # offset -03:00 não desloca a data
    assert pts[-1].ref_date.isoformat() == "2026-09-01" and pts[-1].value == 7695.82
    assert all(p.territory_level == "" and p.territory_code == "" for p in pts)


def test_parse_values_handles_null_invalid_and_bad_types():
    data = {"value": [
        {"SERCODIGO": "X", "VALDATA": "2020-01-01T00:00:00-03:00", "VALVALOR": None, "NIVNOME": "Estados", "TERCODIGO": 12},
        {"SERCODIGO": "X", "VALDATA": "lixo", "VALVALOR": 1.0},
        {"SERCODIGO": "X", "VALDATA": "2020-02-01T00:00:00-03:00", "VALVALOR": "abc"},
        {"SERCODIGO": "X", "VALDATA": "2020-03-01T00:00:00-03:00", "VALVALOR": 3}]}
    pts, skipped = parse_values(data)
    assert skipped == 2 and [p.value for p in pts] == [None, 3.0]  # nulo preservado, não vira 0
    assert pts[0].territory_level == "Estados" and pts[0].territory_code == "12"


def test_parse_rejects_invalid_series_codes_and_non_json():
    assert parse_series({"value": [{"SERCODIGO": "A'; DROP"}, {"SERCODIGO": ""}]}) == []
    from app.collectors.ipeadata import _loads
    with pytest.raises(IpeadataError):
        _loads(b"<html>erro</html>")
    with pytest.raises(IpeadataError):
        _loads(b"[1,2]")


# ---------------- sincronização do catálogo ----------------
def test_sync_catalog_end_to_end_and_idempotent(ic, ipea):
    assert sync(ic)["status"] == "concluida"  # roda catálogo padrão
    run = ic.get("/api/v1/runs?kind=ipeadata").json()["items"][0]
    assert run["items_new"] == 65 + 5 and run["items_failed"] == 0
    assert set(run["result"]["parent_codes_not_listed_by_provider"]) == {37, 18, 38, 29, 31, 40, 41}
    th = ic.get("/api/v1/ipeadata/themes").json()
    assert len(th) == 65 and next(t for t in th if t["code"] == 55)["parent_known"] is False
    assert next(t for t in th if t["name"] == "Câmbio")["parent_known"] is True
    s = ic.get("/api/v1/ipeadata/series").json()
    assert s["total"] == 5 and s["items"][0]["api_url"].endswith("ValoresSerie(SERCODIGO='ABATE_ABPEAV')")
    assert ic.get("/api/v1/ipeadata/series?theme_code=1").json()["total"] == 5
    assert ic.get("/api/v1/ipeadata/series?q=bovinos").json()["total"] == 2
    assert ic.get("/api/v1/ipeadata/series?theme_code=7").json()["total"] == 0
    assert ic.get("/api/v1/ipeadata/series/ABATE_ABQUBV").json()["unit"] == "Cabeça"
    assert ic.get("/api/v1/ipeadata/series/NAOEXISTE").status_code == 404
    # segunda sincronização: nada novo
    sync(ic)
    run2 = ic.get("/api/v1/runs?kind=ipeadata").json()["items"][0]
    assert run2["items_new"] == 0 and run2["items_unchanged"] == 70 and run2["items_updated"] == 0


def test_sync_catalog_detects_updated_series(ic, ipea):
    sync(ic)
    ipea.catalog[0] = {**ipea.catalog[0], "SERATUALIZACAO": "2026-09-30T10:00:00.000-03:00", "UNINOME": "Quilo"}
    sync(ic)
    run = ic.get("/api/v1/runs?kind=ipeadata").json()["items"][0]
    assert run["items_updated"] == 1 and run["items_unchanged"] == 69
    assert ic.get("/api/v1/ipeadata/series/ABATE_ABPEAV").json()["unit"] == "Quilo"


def test_paging_server_caps_page_size_without_nextlink(ic, ipea):
    ipea.catalog = [row(f"S{i:03d}") for i in range(7)]
    ipea.page_cap = 3  # pede 1000, o servidor devolve 3 por vez
    sync(ic)
    assert ic.get("/api/v1/ipeadata/series").json()["total"] == 7
    skips = [int(c["$skip"]) for c in ipea.metadata_calls]
    assert skips == [0, 3, 6, 7]  # avança pelo nº recebido; termina na página vazia


def test_paging_follows_nextlink_same_host(ic, ipea):
    ipea.catalog = [row(f"S{i:03d}") for i in range(5)]
    ipea.page_cap, ipea.next_link = 2, True
    sync(ic)
    assert ic.get("/api/v1/ipeadata/series").json()["total"] == 5


def test_nextlink_to_other_host_is_refused(ipea):
    ipea.catalog = [row(f"S{i}") for i in range(4)]
    orig = ipea.handler
    def evil(req):
        resp = orig(req)
        if "Metadados" in req.url.path:
            body = resp.json(); body["@odata.nextLink"] = "https://evil.example/x"
            return httpx.Response(200, json=body)
        return resp
    ipea.handler = evil
    client = IpeadataClient(ipea.fetcher(), BASE)
    with pytest.raises(IpeadataError, match="outro host"):
        list(client.series_pages(page_size=2))


def test_server_ignoring_skip_fails_loudly_instead_of_looping(ic, ipea):
    ipea.catalog = [row(f"S{i:03d}") for i in range(6)]
    ipea.ignore_skip, ipea.page_cap = True, 2
    run = sync(ic)
    assert run["status"] == "falhou" and "ignorou o parâmetro $skip" in str(run["errors"])
    assert len(ipea.metadata_calls) <= 3  # não entrou em laço
    assert ic.get("/api/v1/ipeadata/series").json()["total"] == 2  # nenhuma duplicata gravada


@pytest.mark.parametrize("status", [400, 500])
def test_orderby_rejected_falls_back_without_it(ic, ipea, status):
    """O servidor real devolve 'An error has occurred.' para opções não suportadas (ex.: /$count)."""
    ipea.reject_orderby, ipea.reject_status = True, status
    run = sync(ic)
    assert run["status"] == "concluida" and ic.get("/api/v1/ipeadata/series").json()["total"] == 5
    assert "$orderby" in ipea.metadata_calls[0] and "$orderby" not in ipea.metadata_calls[-1]


def test_max_series_limit(ic, ipea):
    ipea.catalog = [row(f"S{i:03d}") for i in range(10)]
    sync(ic, max_series=4)
    assert ic.get("/api/v1/ipeadata/series").json()["total"] == 4


def test_api_failure_marks_run_failed_without_breaking_app(ic, ipea):
    ipea.fail(f"{BASE}/Temas", httpx.ConnectError("fora do ar"))
    ipea.handler = lambda req: (_ for _ in ()).throw(httpx.ConnectError("fora do ar"))
    run = sync(ic)
    assert run["status"] == "falhou" and "Falha ao consultar" in str(run["errors"])
    assert ic.get("/health").status_code == 200


# ---------------- valores ----------------
def test_sync_values_flow_idempotent_and_revisions(ic, ipea):
    sync(ic)
    ipea.catalog.append(row("PRECOS12_IPCA12", theme=9, name="IPCA - índice"))
    sync(ic)
    r = sync(ic, scope="valores", series_codes=["PRECOS12_IPCA12"])
    assert r["status"] == "concluida" and r["items_new"] == 15 and r["result"]["series_synced"] == 1
    s = ic.get("/api/v1/ipeadata/series/PRECOS12_IPCA12").json()
    assert s["values_count"] == 15 and s["values_synced_at"]
    v = ic.get("/api/v1/ipeadata/series/PRECOS12_IPCA12/values").json()
    assert v["total"] == 15 and v["items"][0]["ref_date"] == "1979-12-01"
    last = ic.get("/api/v1/ipeadata/series/PRECOS12_IPCA12/values?order=desc&limit=1").json()["items"][0]
    assert last["ref_date"] == "2026-09-01" and last["value"] == 7695.82
    assert ic.get("/api/v1/ipeadata/series/PRECOS12_IPCA12/values?start=2026-08-01&end=2026-09-30").json()["total"] == 2
    # série sem mudança no provedor: pulada (only_stale)
    r2 = sync(ic, scope="valores", series_codes=["PRECOS12_IPCA12"])
    assert r2["result"]["series_skipped_up_to_date"] == 1 and r2["items_new"] == 0
    # provedor atualiza a série e REVISA um valor
    for x in ipea.catalog:
        if x["SERCODIGO"] == "PRECOS12_IPCA12":
            x["SERATUALIZACAO"] = "2026-10-15T09:00:00.000-03:00"
    ipea.values["PRECOS12_IPCA12"][-1] = {**ipea.values["PRECOS12_IPCA12"][-1], "VALVALOR": 7700.0}
    sync(ic)
    r3 = sync(ic, scope="valores", series_codes=["PRECOS12_IPCA12"])
    assert r3["items_updated"] == 1 and r3["items_unchanged"] == 14
    ex = r3["result"]["revised_values_examples"][0]
    assert (ex["date"], ex["old"], ex["new"]) == ("2026-09-01", 7695.82, 7700.0)  # revisão auditável


def test_sync_values_unknown_series_and_provider_error(ic, ipea):
    sync(ic)
    r = sync(ic, scope="valores", series_codes=["NAO_NO_CATALOGO"])
    assert r["items_failed"] == 1 and "catálogo local" in str(r["errors"])
    r = sync(ic, scope="valores", series_codes=["ABATE_ABPEAV"])  # no catálogo, mas sem valores no servidor (404)
    assert r["status"] == "concluida_com_erros" and "ABATE_ABPEAV" in str(r["errors"])


def test_sync_values_by_theme_includes_subthemes(ic, ipea):
    ipea.catalog = [row("A1", theme=10), row("A2", theme=7), row("A3", theme=999)]
    ipea.values = {c: load("valores_PRECOS12_IPCA12.json")["value"] for c in ("A1", "A2", "A3")}
    sync(ic)
    r = sync(ic, scope="valores", theme_codes=[10])
    assert r["result"]["series_synced"] == 1
    assert ic.get("/api/v1/ipeadata/series?has_values=true").json()["total"] == 1


def test_sync_values_limit_defers_the_rest(ic, ipea):
    ipea.catalog = [row(f"B{i}", theme=7) for i in range(4)]
    ipea.values = {f"B{i}": load("valores_PRECOS12_IPCA12.json")["value"] for i in range(4)}
    sync(ic)
    r = sync(ic, scope="valores", theme_codes=[7], max_series=3)
    assert r["result"]["series_synced"] == 3 and r["result"]["series_deferred_by_limit"] == 1


# ---------------- validação e segurança ----------------
def test_validation_and_auth(ic):
    assert ic.post("/api/v1/ipeadata/sync", json={}).status_code == 401
    h = AUTH
    assert ic.post("/api/v1/ipeadata/sync", headers=h, json={"scope": "valores"}).status_code == 422
    assert ic.post("/api/v1/ipeadata/sync", headers=h, json={"scope": "valores", "series_codes": ["X'); DROP TABLE"]}).status_code == 422
    assert ic.post("/api/v1/ipeadata/sync", headers=h, json={"scope": "outro"}).status_code == 422
    assert ic.get("/api/v1/ipeadata/series").status_code == 200  # leitura pública


def test_client_rejects_bad_series_code_and_private_base(ipea):
    c = IpeadataClient(ipea.fetcher(), BASE)
    with pytest.raises(IpeadataError):
        c.values("x'/../../etc")
    internal = IpeadataClient(ipea.fetcher(), "http://internal.test/api/odata4")
    from app.collectors.safe_fetch import UnsafeURLError
    with pytest.raises(UnsafeURLError):
        internal.themes()  # a proteção SSRF vale também para o conector


def test_orderby_failing_everywhere_still_fails_clearly(ic, ipea):
    ipea.handler = lambda req: httpx.Response(500, json={"error": {"code": "", "message": "An error has occurred."}})
    run = sync(ic)
    assert run["status"] == "falhou" and "Falha ao consultar" in str(run["errors"])


def test_unstable_order_between_pages_raises_warning(ic, ipea):
    ipea.catalog = [row(f"S{i:03d}") for i in range(6)]
    ipea.page_cap, ipea.unstable_order = 3, True
    run = sync(ic)
    assert run["result"]["duplicate_rows_between_pages"] >= 1 and "ordem do servidor" in run["result"]["warning"]
    assert ic.get("/api/v1/ipeadata/series").json()["total"] == 6  # upsert por código: sem duplicatas no banco


def test_max_series_limits_the_requested_page_size(ic, ipea):
    ipea.catalog = [row(f"S{i:03d}") for i in range(10)]
    sync(ic, max_series=4)
    assert [c["$top"] for c in ipea.metadata_calls] == ["4"]  # pede só 4, não 1000


def test_ipeadata_requests_use_longer_timeout(ic, ipea):
    sync(ic)
    assert ipea.timeouts and all(t == 90.0 for t in ipea.timeouts)  # não os 15 s das páginas web


def test_swagger_default_body_for_sync_is_catalog_only(ic):
    spec = ic.get("/openapi.json").json()
    ex = spec["components"]["schemas"]["IpeadataSyncIn"]["examples"]
    assert ex[0] == {"scope": "catalogo"}
