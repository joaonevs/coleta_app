from app.collectors.html import parse_html
from app.collectors.rss import parse_feed
from app.collectors.base import RawDocument
from app.models import Document, DocumentVersion
from app.services.ingest import ingest_document
from sqlalchemy import select, func
from tests.conftest import ARTICLE, RSS


def test_parse_feed_missing_and_invalid_dates():
    docs = parse_feed(RSS.encode())
    assert len(docs) == 2
    assert docs[0].published_at is not None and docs[0].original_id == "g1"
    assert docs[1].published_at is None  # data inválida -> None, nunca inventada


def test_parse_html_extracts_and_ignores_scripts():
    d = parse_html(ARTICLE, "https://gov.example/n/1")
    assert d.title == "Licitação" and d.author == "Assessoria"
    assert d.published_at.year == 2026 and "alert(1)" not in d.text
    assert "R$ 2 milhões" in d.text


def test_parse_html_empty_page():
    d = parse_html("<html><body></body></html>", "https://x.example/")
    assert d.text is None and d.extraction_state == "vazio" and d.published_at is None


def test_dedup_by_url_and_versioning(db):
    r = ingest_document(db, RawDocument(url="https://a.example/p?utm_x=1", title="T", text="texto um"), None)
    assert r.action == "novo"
    assert ingest_document(db, RawDocument(url="https://a.example/p", title="T", text="texto  um"), None).action == "inalterado"
    r3 = ingest_document(db, RawDocument(url="https://a.example/p", title="T2", text="texto dois"), None)
    assert r3.action == "atualizado"
    db.commit()
    assert db.scalar(select(func.count()).select_from(Document)) == 1
    versions = db.scalars(select(DocumentVersion).order_by(DocumentVersion.id)).all()
    assert [v.text for v in versions] == ["texto um", "texto dois"]  # histórico preservado


def test_same_content_other_url_marked_duplicate_not_deleted(db):
    txt = "mesmo comunicado oficial publicado em dois endereços diferentes. " * 5
    a = ingest_document(db, RawDocument(url="https://a.example/1", text=txt), None).document
    b = ingest_document(db, RawDocument(url="https://b.example/2", text=txt), None).document
    db.commit()
    assert b.duplicate_of_id == a.id and b.processing_status == "duplicado"


def test_revert_to_previous_content_does_not_break_unique_version(db):
    for t in ("v1", "v2", "v1"):
        ingest_document(db, RawDocument(url="https://a.example/rev", text=t), None)
    db.commit()
    assert db.scalar(select(func.count()).select_from(DocumentVersion)) == 2


BLOCK = "<html><body><p>JavaScript is disabled in your browser. Please enable JavaScript to proceed.</p></body></html>"


def test_block_page_is_not_stored_as_content(client, web):
    """Regressão: o PyPI serviu uma página anti-bot que foi gravada como texto e substituiu o resumo."""
    from tests.conftest import AUTH, RSS
    web.add("https://gov.example/feed.xml", RSS, ctype="application/rss+xml")
    web.add("https://gov.example/n/1?utm_source=x", BLOCK)
    web.add("https://gov.example/n/2", BLOCK)
    client.post("/api/v1/sources", headers=AUTH, json={"name": "Gov", "url": "https://gov.example/feed.xml", "source_type": "rss"})
    r = client.post("/api/v1/collection/run", headers=AUTH, json={}).json()
    docs = client.get("/api/v1/documents").json()["items"]
    assert len(docs) == 2
    d = client.get(f"/api/v1/documents/{docs[0]['id']}").json()
    assert "JavaScript" not in d["text"]  # mantém o resumo do feed
    assert "bloqueio" in d["meta"]["full_text_error"].lower() and not d["meta"].get("full_text")
    assert all(x["duplicate_of_id"] is None for x in docs)


def test_html_source_blocked_page_fails_loudly(client, web):
    from tests.conftest import AUTH
    web.add("https://gov.example/p", BLOCK)
    client.post("/api/v1/sources", headers=AUTH, json={"name": "Pag", "url": "https://gov.example/p"})
    r = client.post("/api/v1/collection/run", headers=AUTH, json={}).json()
    run = client.get(f"/api/v1/runs/{r['id']}").json()
    assert run["items_failed"] == 1 and run["items_new"] == 0 and "bloqueio" in str(run["errors"]).lower()
    assert client.get("/api/v1/documents").json()["total"] == 0


def test_short_identical_texts_not_flagged_duplicate(db):
    from app.collectors.base import RawDocument
    from app.services.ingest import ingest_document
    a = ingest_document(db, RawDocument(url="https://a.example/1", text="Sem descrição."), None).document
    b = ingest_document(db, RawDocument(url="https://b.example/2", text="Sem descrição."), None).document
    assert b.duplicate_of_id is None
