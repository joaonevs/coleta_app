import pytest
from app.models import Claim, Document
from app.verification.assess import EvidenceView, assess, independent_groups
from app.verification.deterministic import compare, extract_dates, extract_money
from app.verification.extractor import extract_claims
from tests.conftest import AUTH

CLAIM = "A prefeitura anunciou licitação de R$ 2 milhões para obras públicas em janeiro de 2026."


def ev(i, dom, text, rel="apoio", primary=False):
    return EvidenceView(i, dom, text, rel, primary)


def test_no_evidence_is_inconclusive_never_false():
    a = assess(CLAIM, [])
    assert a.status == "inconclusiva" and a.strength == 0.0 and "falsidade" in a.explanation
    assert a.status not in ("contradita",) and not a.needs_review


def test_only_context_evidence_is_inconclusive():
    assert assess(CLAIM, [ev(1, "a.example", "contexto qualquer sobre obras", "contexto")]).status == "inconclusiva"


def test_republications_count_as_one_independent_source():
    t = "A prefeitura anunciou nesta segunda-feira licitação de R$ 2 milhões para obras públicas na cidade."
    items = [ev(1, "a.example", t), ev(2, "b.example", t), ev(3, "c.example", t + " Leia mais.")]
    assert len(independent_groups(items)) == 1
    a = assess(CLAIM, items)
    assert a.status == "inconclusiva" and a.factors["grupos_independentes_apoio"] == 1


def test_same_domain_is_not_independent():
    items = [ev(1, "a.example", "texto totalmente diferente sobre licitação de R$ 2 milhões em obras"),
             ev(2, "a.example", "outro conteúdo distinto da mesma fonte falando de R$ 2 milhões em obras")]
    assert len(independent_groups(items)) == 1


def test_two_independent_sources_corroborate():
    a = assess(CLAIM, [ev(1, "a.example", "Prefeitura divulgou licitação de R$ 2 milhões para obras em 05/01/2026."),
                       ev(2, "b.example", "Edital prevê R$ 2 milhões em obras públicas, publicado em 05/01/2026.")])
    assert a.status == "corroborada" and a.strength >= 0.6


def test_primary_document_corroborates_single_source():
    assert assess(CLAIM, [ev(1, "gov.example", "Edital: valor estimado R$ 2 milhões.", primary=True)]).status == "corroborada"


def test_high_impact_goes_to_human_review_even_if_supported():
    a = assess(CLAIM, [ev(1, "gov.example", "Edital: R$ 2 milhões.", primary=True)], high_impact=True)
    assert a.status == "aguardando_revisao" and a.suggested_status == "corroborada"


def test_sources_disagree_preserves_both_and_requests_review():
    a = assess(CLAIM, [ev(1, "a.example", "Valor de R$ 2 milhões confirmado pelo edital.", "apoio", True),
                       ev(2, "b.example", "O valor correto do edital é outro, segundo o diário.", "contradicao", True)])
    assert a.status == "aguardando_revisao" and a.needs_review
    assert a.factors["evidencias_apoio"] == 1 and a.factors["evidencias_contradicao"] == 1


def test_contradiction_is_never_automatically_final():
    a = assess(CLAIM, [ev(1, "gov.example", "Documento oficial indica outra coisa.", "contradicao", True)])
    assert a.status == "aguardando_revisao" and a.suggested_status == "contradita"
    weak = assess(CLAIM, [ev(1, "blog.example", "Dizem que não foi bem assim.", "contradicao")])
    assert weak.status == "inconclusiva"


def test_numeric_divergence_is_flagged_not_called_false():
    a = assess(CLAIM, [ev(1, "gov.example", "Contrato assinado no valor de R$ 5 milhões.", "apoio", True)])
    assert a.status == "aguardando_revisao" and a.notes and "escopo" in a.notes[0].lower()
    assert a.suggested_status == "parcialmente_corroborada"


def test_deterministic_extractors():
    assert extract_money("R$ 5 mil e R$ 3 milhões") == [5e3, 3e6]  # regressão: "mil" x "milhões"
    assert extract_money("R$ 500 milhões e R$ 1.234,50 e R$ 2 bilhões") == [500e6, 1234.5, 2e9]
    assert [d.isoformat() for d in extract_dates("em 05/01/2026 e 3 de março de 2025")] == ["2026-01-05", "2025-03-03"]
    assert compare("R$ 2 milhões", "R$ 2.000.000,00") == []  # mesmo valor, outra escrita
    assert compare("R$ 2 milhões", "R$ 3 milhões")
    assert extract_dates("31/02/2026") == []  # inválida


def test_claim_extractor_skips_opinion_questions_and_flags_hedges():
    text = ("O governo anunciou um investimento de R$ 500 milhões em 2026. Será que isso funciona bem para todos? "
            "Acho que o projeto talvez melhore a vida de todos nós em muitos aspectos importantes. "
            "Segundo o ministério, a obra foi concluída em 12/03/2026 conforme o cronograma oficial.")
    cl = extract_claims(text)
    texts = [c.text for c in cl]
    assert any("R$ 500 milhões" in t for t in texts) and not any("Será que" in t for t in texts)
    assert next(c for c in cl if "concluída" in c.text).attributed_to == "ministério"
    assert extract_claims(None) == [] and extract_claims("") == []


# ---- fluxo via API
@pytest.fixture
def doc_id(db):
    d = Document(title="Doc", url="https://gov.example/d", canonical_url="https://gov.example/d",
                 collected_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc),
                 text="O governo anunciou investimento de R$ 500 milhões em 2026. Texto adicional longo o bastante.")
    db.add(d); db.commit()
    return d.id


def test_claim_flow_no_evidence_then_evidence_then_human_review(client, doc_id):
    c = client.post("/api/v1/claims", headers=AUTH, json={"document_id": doc_id, "text": CLAIM, "high_impact": True}).json()
    assert c["status"] == "nao_verificada"
    assert client.post("/api/v1/claims", headers=AUTH, json={"document_id": doc_id, "text": CLAIM}).json()["id"] == c["id"]  # idempotente
    v = client.post(f"/api/v1/claims/{c['id']}/verify", headers=AUTH).json()
    assert v["claim"]["status"] == "inconclusiva" and v["claim"]["evidence_strength"] == 0.0
    e = client.post(f"/api/v1/claims/{c['id']}/evidence", headers=AUTH, json={
        "url": "https://gov.example/edital.pdf", "excerpt": "Valor estimado: R$ 2 milhões.", "relation": "apoio", "is_primary": True})
    assert e.status_code == 201
    dup = client.post(f"/api/v1/claims/{c['id']}/evidence", headers=AUTH, json={
        "url": "https://gov.example/edital.pdf", "excerpt": "Valor estimado: R$ 2 milhões.", "relation": "apoio", "is_primary": True})
    assert dup.json()["id"] == e.json()["id"]
    assert len(client.get(f"/api/v1/claims/{c['id']}/evidence").json()) == 1
    v = client.post(f"/api/v1/claims/{c['id']}/verify", headers=AUTH).json()
    assert v["claim"]["status"] == "aguardando_revisao" and v["needs_review"]  # alto impacto
    reviews = client.get("/api/v1/reviews").json()
    assert reviews["total"] == 1
    client.post(f"/api/v1/claims/{c['id']}/verify", headers=AUTH)  # não duplica tarefa
    assert client.get("/api/v1/reviews").json()["total"] == 1
    tid = reviews["items"][0]["id"]
    assert client.post(f"/api/v1/reviews/{tid}/decision", headers=AUTH, json={"reviewer": "Ana", "decision": "aguardando_revisao", "justification": "justificativa longa"}).status_code == 422
    assert client.post(f"/api/v1/reviews/{tid}/decision", headers=AUTH, json={"reviewer": "Ana", "decision": "corroborada", "justification": "curta"}).status_code == 422
    ok = client.post(f"/api/v1/reviews/{tid}/decision", headers=AUTH, json={"reviewer": "Ana", "decision": "corroborada", "justification": "Conferi o edital original."})
    assert ok.status_code == 200
    assert client.get(f"/api/v1/claims/{c['id']}").json()["status"] == "corroborada"
    assert "Decisão humana" in client.get(f"/api/v1/claims/{c['id']}").json()["status_explanation"]
    assert client.post(f"/api/v1/reviews/{tid}/decision", headers=AUTH, json={"reviewer": "Ana", "decision": "corroborada", "justification": "de novo, outra vez"}).status_code == 422
    assert client.get("/api/v1/runs?kind=verificacao").json()["total"] >= 2


def test_extract_claims_endpoint_and_404s(client, doc_id):
    out = client.post(f"/api/v1/documents/{doc_id}/extract-claims", headers=AUTH).json()
    assert out and out[0]["extraction_method"] == "heuristica_v1"
    assert client.post("/api/v1/documents/999/extract-claims", headers=AUTH).status_code == 404
    assert client.post("/api/v1/claims/999/verify", headers=AUTH).status_code == 404
    assert client.post("/api/v1/claims", headers=AUTH, json={"document_id": 999, "text": CLAIM}).status_code == 404
    assert client.get("/api/v1/claims?status=nao_verificada").json()["total"] == len(out)
