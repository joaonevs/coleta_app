"""Ponte série->evidência, candidatos de evidência, extração de números e independência por origem."""
import datetime as dt
import pytest
from app.db.base import utcnow
from app.models import Document, SeriesValue, StatSeries
from app.verification.assess import EvidenceView, assess, independent_groups
from app.verification.numbers import (extract_numbers, extract_percentages, extract_periods, period_bounds)
from app.verification.series_bridge import compare_values, scale_of
from tests.conftest import AUTH

CLAIM_TXT = "O índice de preços IPCA fechou setembro de 2026 em 7.695,82 pontos, segundo o instituto."


# ---------------- números e períodos ----------------
def test_extract_percentages_numbers_and_periods():
    t = "O IPCA subiu 0,48% em setembro de 2026, fechando em 7.695,82 pontos; meta de R$ 2 milhões fixada em 05/01/2026, revista em 03/2025 e em 2024."
    assert extract_percentages(t) == [0.48]
    assert extract_numbers(t) == [7695.82]  # exclui %, R$, datas e anos
    assert extract_periods(t) == ["2024", "2025-03", "2026-01-05", "2026-09"]  # '2026' solto é redundante
    assert extract_periods("sem período nenhum aqui") == [] and extract_periods("em setembro") == []


def test_extract_numbers_pt_br_formats_and_false_positives():
    assert extract_numbers("foram 1.234 casos e 12,5 mil") == [1234.0, 12.5]
    assert extract_numbers("em 2025 houve 3 eventos") == [3.0]
    assert extract_periods("data 15/03/2026") == ["2026-03-15"]  # não confunde dd/mm/aaaa com mm/aaaa


def test_period_bounds():
    assert period_bounds("2026-02") == (dt.date(2026, 2, 1), dt.date(2026, 2, 28))
    assert period_bounds("2024-02")[1] == dt.date(2024, 2, 29)
    assert period_bounds("2026-12")[1] == dt.date(2026, 12, 31)
    assert period_bounds("2026-09-15") == (dt.date(2026, 9, 15),) * 2


def test_compare_values_scale_and_tolerance():
    assert compare_values(100.0, 100.4, None, 0.5).matched is True
    assert compare_values(100.0, 101.0, None, 0.5).matched is False
    c = compare_values(1_234_000, 1234.0, "mil", 0.5)
    assert c.matched and c.matched_after_scale and "multiplicador" in c.warnings[0]
    assert scale_of("milhões") == 1e6 and scale_of("-") == 1.0 and scale_of(None) == 1.0
    n = compare_values(None, 5.0, None, 0.5)
    assert n.matched is None and n.relative_diff is None


# ---------------- independência por origem ----------------
def ev(i, dom, text, origin=None, rel="apoio", primary=False):
    return EvidenceView(i, dom, text, rel, primary, None, origin)


def test_same_origin_from_different_sites_is_not_independent():
    a = ev(1, "www.ipeadata.gov.br", "série X valor 10 em 2026", "IBGE")
    b = ev(2, "www.ibge.gov.br", "tabela Y com valor 10 divulgada", "ibge")  # mesma origem, grafia diferente
    assert len(independent_groups([a, b])) == 1
    r = assess("O valor foi 10 em 2026.", [a, b])
    assert r.status == "inconclusiva" and r.factors["grupos_independentes_apoio"] == 1


def test_different_origins_are_independent_and_corroborate():
    a = ev(1, "www.ipeadata.gov.br", "série X valor 10 em 2026 (agregador)", "IBGE")
    b = ev(2, "api.bcb.gov.br", "série SGS Z valor 10 em 2026 do banco", "Banco Central")
    assert len(independent_groups([a, b])) == 2
    assert assess("O valor foi 10 em 2026.", [a, b]).status == "corroborada"


def test_missing_origin_does_not_group_unrelated_evidence():
    assert len(independent_groups([ev(1, "a.example", "um texto longo sobre alfa beta gama delta"),
                                   ev(2, "b.example", "outro texto totalmente diferente sobre epsilon zeta")])) == 2


# ---------------- ponte série -> evidência (API) ----------------
@pytest.fixture
def world(db):
    d = Document(title="Doc", url="https://noticia.example/a", canonical_url="https://noticia.example/a",
                 collected_at=utcnow(), text="Texto da notícia.")
    db.add(d)
    db.add(StatSeries(code="PRECOS12_IPCA12", provider="ipeadata", name="IPCA - geral - índice (dez. 1993 = 100)",
                      comment="Índice nacional de preços ao consumidor amplo.", unit="(P/ índice)", multiplier="-",
                      source_acronym="IBGE", periodicity="Mensal", synced_at=utcnow(), values_count=3,
                      provider_updated_at=utcnow()))
    db.add(StatSeries(code="ABATE_X", provider="ipeadata", name="Abate - bovinos - quantidade", unit="Cabeça",
                      multiplier="mil", source_acronym="IBGE", synced_at=utcnow(), values_count=1))
    db.add(StatSeries(code="DIARIA", provider="ipeadata", name="Câmbio diário", unit="R$", source_acronym="BCB",
                      synced_at=utcnow(), values_count=3))
    db.add(StatSeries(code="SEMVAL", provider="ipeadata", name="Sem valores", synced_at=utcnow(), values_count=0))
    db.add(StatSeries(code="OUTRO:1", provider="desconhecido", name="De outro provedor", synced_at=utcnow(),
                      values_count=1, source_url="www.exemplo.gov.br/dados"))
    db.add(StatSeries(code="OUTRO:2", provider="desconhecido", name="Sem URL", synced_at=utcnow(), values_count=1))
    db.flush()
    for code, date_, v in [("PRECOS12_IPCA12", "2026-07-01", 7600.0), ("PRECOS12_IPCA12", "2026-08-01", 7650.5),
                           ("PRECOS12_IPCA12", "2026-09-01", 7695.82), ("ABATE_X", "2026-09-01", 1234.0),
                           ("DIARIA", "2026-09-01", 5.1), ("DIARIA", "2026-09-02", 5.2), ("DIARIA", "2026-09-03", None),
                           ("OUTRO:1", "2026-09-01", 9.0), ("OUTRO:2", "2026-09-01", 9.0)]:
        db.add(SeriesValue(series_code=code, ref_date=dt.date.fromisoformat(date_), value=v))
    db.commit()
    return d.id


@pytest.fixture
def claim(client, world):
    return client.post("/api/v1/claims", headers=AUTH, json={"document_id": world, "text": CLAIM_TXT}).json()["id"]


def post(client, cid, **body):
    return client.post(f"/api/v1/claims/{cid}/evidence/from-series", headers=AUTH, json=body)


def test_match_creates_supporting_non_primary_evidence_with_origin(client, claim):
    r = post(client, claim, series_code="PRECOS12_IPCA12", period="2026-09", claimed_value=7695.82)
    assert r.status_code == 201, r.text
    j = r.json()
    ev = j["evidence"]
    assert ev["relation"] == "apoio" and ev["is_primary"] is False and ev["origin"] == "IBGE"
    assert ev["url"] == "https://www.ipeadata.gov.br/api/odata4/ValoresSerie(SERCODIGO='PRECOS12_IPCA12')"
    assert "2026-09-01 = 7695.82" in ev["excerpt"] and "fonte original: IBGE" in ev["excerpt"]
    assert j["comparison"]["matched"] is True and any("NÃO primária" in w for w in j["warnings"])
    # sozinha, uma evidência não primária NÃO corrobora
    v = client.post(f"/api/v1/claims/{claim}/verify", headers=AUTH).json()
    assert v["claim"]["status"] == "inconclusiva"


def test_mismatch_becomes_contradiction_that_goes_to_review_only_if_primary(client, claim):
    r = post(client, claim, series_code="PRECOS12_IPCA12", period="2026-09", claimed_value=8000.0)
    ev = r.json()["evidence"]
    assert ev["relation"] == "contradicao" and r.json()["comparison"]["matched"] is False
    assert any("mesma série/medida" in w for w in r.json()["warnings"])
    assert client.post(f"/api/v1/claims/{claim}/verify", headers=AUTH).json()["claim"]["status"] == "inconclusiva"
    # fonte primária + contradição => revisão humana, nunca 'contradita' automática
    post(client, claim, series_code="PRECOS12_IPCA12", period="2026-08", claimed_value=8000.0, is_primary=True)
    v = client.post(f"/api/v1/claims/{claim}/verify", headers=AUTH).json()
    assert v["claim"]["status"] == "aguardando_revisao" and v["suggested_status"] == "contradita"
    assert client.get("/api/v1/reviews").json()["total"] == 1


def test_scale_difference_is_not_treated_as_contradiction(client, claim):
    r = post(client, claim, series_code="ABATE_X", period="2026-09", claimed_value=1_234_000)
    j = r.json()
    assert j["evidence"]["relation"] == "apoio" and j["comparison"]["matched_after_scale"] is True
    assert any("multiplicador" in w for w in j["warnings"]) and "multiplicador: mil" in j["evidence"]["excerpt"]


def test_no_claimed_value_registers_context_only(client, claim):
    j = post(client, claim, series_code="PRECOS12_IPCA12", period="2026-07").json()
    assert j["evidence"]["relation"] == "contexto" and j["comparison"]["matched"] is None


def test_explicit_relation_overrides_auto(client, claim):
    j = post(client, claim, series_code="PRECOS12_IPCA12", period="2026-09", claimed_value=1.0, relation="contexto").json()
    assert j["evidence"]["relation"] == "contexto" and j["comparison"]["matched"] is False


def test_ambiguous_and_missing_periods_and_values(client, claim):
    r = post(client, claim, series_code="DIARIA", period="2026-09")
    assert r.status_code == 422 and "Período ambíguo" in r.json()["detail"] and "2026-09-01" in r.json()["detail"]
    assert post(client, claim, series_code="DIARIA", period="2026-09-02").json()["evidence"]["excerpt"].count("5.2") == 1
    assert post(client, claim, series_code="DIARIA", period="2026-09-03").status_code == 422  # ponto sem dado
    assert post(client, claim, series_code="PRECOS12_IPCA12", period="2030-01").status_code == 404
    assert post(client, claim, series_code="PRECOS12_IPCA12", period="2026-13").status_code in (404, 422)
    assert post(client, claim, series_code="PRECOS12_IPCA12", period="setembro").status_code == 422


def test_series_errors_and_provider_without_citation_url(client, claim):
    assert post(client, claim, series_code="NAOEXISTE", period="2026-09").status_code == 404
    r = post(client, claim, series_code="SEMVAL", period="2026-09")
    assert r.status_code == 409 and "sincronizados" in r.json()["detail"]
    ok = post(client, claim, series_code="OUTRO:1", period="2026-09").json()["evidence"]
    assert ok["url"] == "https://www.exemplo.gov.br/dados"  # provedor não registrado: usa source_url da série
    r = post(client, claim, series_code="OUTRO:2", period="2026-09")
    assert r.status_code == 422 and "URL de citação" in r.json()["detail"]
    assert client.post("/api/v1/claims/999/evidence/from-series", headers=AUTH, json={"series_code": "X", "period": "2026"}).status_code == 404


def test_idempotent_and_auth_and_validation(client, claim):
    a = post(client, claim, series_code="PRECOS12_IPCA12", period="2026-09", claimed_value=7695.82).json()["evidence"]["id"]
    b = post(client, claim, series_code="PRECOS12_IPCA12", period="2026-09", claimed_value=7695.82).json()["evidence"]["id"]
    assert a == b and len(client.get(f"/api/v1/claims/{claim}/evidence").json()) == 1
    assert client.post(f"/api/v1/claims/{claim}/evidence/from-series",
                       json={"series_code": "X", "period": "2026"}).status_code == 401
    assert post(client, claim, series_code="X'; DROP", period="2026").status_code == 422
    assert post(client, claim, series_code="X", period="2026-9").status_code == 422
    assert post(client, claim, series_code="X", period="2026", tolerance_pct=99).status_code == 422


def _add_series(db, code, origin, value=7695.82, url="www.outrofornecedor.gov.br/dados"):
    db.add(StatSeries(code=code, provider="desconhecido", name="Índice de preços (outro fornecedor)",
                      source_acronym=origin, source_url=url, synced_at=utcnow(), values_count=1))
    db.flush()
    db.add(SeriesValue(series_code=code, ref_date=dt.date(2026, 9, 1), value=value))
    db.commit()


def test_same_origin_via_two_sites_is_one_confirmation_different_origin_is_two(client, db, claim):
    _add_series(db, "AGREG:1", origin="IBGE", url="www.agregador-a.gov.br/s")       # mesma origem do Ipeadata/IBGE
    post(client, claim, series_code="PRECOS12_IPCA12", period="2026-09", claimed_value=7695.82)
    post(client, claim, series_code="AGREG:1", period="2026-09", claimed_value=7695.82)
    v = client.post(f"/api/v1/claims/{claim}/verify", headers=AUTH).json()
    assert v["factors"]["evidencias_apoio"] == 2 and v["factors"]["grupos_independentes_apoio"] == 1
    assert v["claim"]["status"] == "inconclusiva"  # dois sites, mas um só dado original (IBGE)
    _add_series(db, "BCB:1", origin="Banco Central", url="api.bcb.gov.br/dados/serie/1")
    post(client, claim, series_code="BCB:1", period="2026-09", claimed_value=7695.82)
    v = client.post(f"/api/v1/claims/{claim}/verify", headers=AUTH).json()
    assert v["factors"]["grupos_independentes_apoio"] == 2 and v["claim"]["status"] == "corroborada"


# ---------------- candidatos ----------------
def test_series_candidates_rank_by_text_and_do_not_select(client, claim):
    j = client.get(f"/api/v1/claims/{claim}/series-candidates").json()
    assert j["detected"]["periods"] == ["2026-09"] and j["detected"]["numbers"] == [7695.82]
    codes = [c["code"] for c in j["candidates"]]
    assert codes[0] == "PRECOS12_IPCA12"  # 'índice' e 'preços' no nome
    top = j["candidates"][0]
    assert top["has_values"] and top["source_acronym"] == "IBGE" and top["citation_url"].endswith("(SERCODIGO='PRECOS12_IPCA12')")
    assert "SUGESTÃO" in client.get(f"/api/v1/claims/{claim}/series-candidates").text or "Sugestões" in j["note"]
    assert client.get("/api/v1/claims/999/series-candidates").status_code == 404


def test_providers_and_generic_series_routes(client, world):
    assert {"key": "ipeadata", "label": "Ipeadata"} in client.get("/api/v1/series/providers").json()
    assert client.get("/api/v1/series?provider=ipeadata").json()["total"] == 4
    assert client.get("/api/v1/series?provider=desconhecido").json()["total"] == 2
    assert client.get("/api/v1/series/OUTRO:1").json()["provider"] == "desconhecido"
    assert client.get("/api/v1/ipeadata/series/OUTRO:1").status_code == 404  # rota do Ipeadata só vê o Ipeadata
    assert client.get("/api/v1/series/PRECOS12_IPCA12/values?order=desc&limit=1").json()["items"][0]["value"] == 7695.82


def add_doc(db, url, text, title="T"):
    d = Document(title=title, url=url, canonical_url=url, collected_at=utcnow(), text=text)
    db.add(d); db.commit(); return d.id


def test_evidence_candidates_other_sites_only_and_flags_republication(client, db, world):
    cid = client.post("/api/v1/claims", headers=AUTH, json={
        "document_id": world,
        "text": "O governo anunciou investimento de R$ 500 milhões em obras de saneamento básico em 2026."}).json()["id"]
    good = add_doc(db, "https://orgao.example/n1", "Nota. O governo anunciou investimento de R$ 500 milhões em obras de saneamento básico em 2026. Outras frases sem relação alguma aqui.")
    related = add_doc(db, "https://outro.example/n2", "A pasta confirmou investimento em obras de saneamento básico para a região, com R$ 500 milhões previstos.")
    unrelated = add_doc(db, "https://terceiro.example/n3", "Receita de bolo de cenoura com cobertura de chocolate e muito açúcar.")
    samehost = add_doc(db, "https://noticia.example/outra", "O governo anunciou investimento de R$ 500 milhões em obras de saneamento básico em 2026.")
    j = client.get(f"/api/v1/claims/{cid}/evidence-candidates").json()
    ids = [c["document_id"] for c in j["candidates"]]
    assert unrelated not in ids and samehost not in ids and world not in ids  # irrelevante, mesmo site, próprio documento
    assert good in ids and related in ids
    by = {c["document_id"]: c for c in j["candidates"]}
    assert by[good]["possible_republication"] is True and "republicação" in by[good]["warning"]
    assert by[related]["possible_republication"] is False and by[related]["matched_numbers"] == []  # 500 em 'R$' é dinheiro, não número solto
    assert by[related]["suggested_evidence"]["relation"] is None and by[related]["suggested_evidence"]["document_id"] == related
    assert "NÃO é evidência" in j["note"] or "NÃO" in j["note"]


def test_evidence_candidates_excludes_duplicates_of_claim_document(client, db, world):
    txt = "O governo anunciou investimento de R$ 500 milhões em obras de saneamento básico em 2026. " * 3
    d1 = db.get(Document, world); d1.text = txt; db.commit()
    cid = client.post("/api/v1/claims", headers=AUTH, json={"document_id": world, "text": txt[:90]}).json()["id"]
    dup = add_doc(db, "https://copia.example/x", txt)
    db.get(Document, dup).duplicate_of_id = world; db.commit()
    ids = [c["document_id"] for c in client.get(f"/api/v1/claims/{cid}/evidence-candidates").json()["candidates"]]
    assert dup not in ids


def test_candidates_register_as_evidence_through_normal_route(client, db, world):
    cid = client.post("/api/v1/claims", headers=AUTH, json={"document_id": world, "text": "O ministério publicou a portaria de saneamento básico em 2026."}).json()["id"]
    d = add_doc(db, "https://dou.example/p", "Publicada a portaria de saneamento básico pelo ministério em 2026, conforme o edital.")
    c = client.get(f"/api/v1/claims/{cid}/evidence-candidates").json()["candidates"][0]
    r = client.post(f"/api/v1/claims/{cid}/evidence", headers=AUTH, json={**c["suggested_evidence"], "relation": "apoio", "origin": "Imprensa Nacional"})
    assert r.status_code == 201 and r.json()["origin"] == "Imprensa Nacional" and r.json()["document_id"] == d
