"""Persistência de documentos: deduplicação por URL canônica e por hash, versionamento."""
from dataclasses import dataclass
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.collectors.base import RawDocument
from app.collectors.normalize import content_hash, normalize_url
from app.db.base import utcnow
from app.models import Document, DocumentVersion


@dataclass
class IngestResult:
    action: str  # novo | atualizado | inalterado
    document: Document


def ingest_document(session: Session, raw: RawDocument, source_id: int | None,
                    extra_meta: dict | None = None) -> IngestResult:
    canonical = normalize_url(raw.url)
    chash = content_hash(raw.text) if raw.text else None
    now = utcnow()
    doc = session.scalar(select(Document).where(Document.canonical_url == canonical))

    if doc is None:
        doc = Document(
            source_id=source_id, original_id=raw.original_id, title=raw.title, url=raw.url,
            canonical_url=canonical, author=raw.author, published_at=raw.published_at,
            collected_at=now, text=raw.text, content_hash=chash,
            extraction_state=raw.extraction_state, http_etag=raw.etag,
            http_last_modified=raw.last_modified,
            meta={**raw.meta, **(extra_meta or {}), **({"updated_at": raw.updated_at.isoformat()}
                                                       if raw.updated_at else {})})
        if chash and len(raw.text or "") >= 200:  # textos curtos/genéricos colidem à toa
            twin = session.scalar(select(Document).where(Document.content_hash == chash)
                                  .order_by(Document.id).limit(1))
            if twin:  # mesmo conteúdo em outra URL: guardamos, mas marcamos como duplicata
                doc.duplicate_of_id = twin.id
                doc.processing_status = "duplicado"
        try:
            with session.begin_nested():
                session.add(doc)
                session.flush()
                if chash:
                    session.add(DocumentVersion(document_id=doc.id, title=raw.title, text=raw.text,
                                                content_hash=chash, captured_at=now))
            return IngestResult("novo", doc)
        except IntegrityError:  # execução concorrente criou o mesmo documento
            doc = session.scalar(select(Document).where(Document.canonical_url == canonical))
            if doc is None:
                raise

    if chash is None or chash == doc.content_hash:
        doc.collected_at = now
        if raw.etag:
            doc.http_etag, doc.http_last_modified = raw.etag, raw.last_modified
        return IngestResult("inalterado", doc)

    # conteúdo mudou: preserva o histórico e atualiza o documento corrente
    already = session.scalar(select(DocumentVersion).where(
        DocumentVersion.document_id == doc.id, DocumentVersion.content_hash == chash))
    if already is None:
        session.add(DocumentVersion(document_id=doc.id, title=raw.title, text=raw.text,
                                    content_hash=chash, captured_at=now))
    doc.title, doc.text, doc.content_hash = raw.title or doc.title, raw.text, chash
    doc.published_at = raw.published_at or doc.published_at
    doc.author = raw.author or doc.author
    doc.collected_at, doc.extraction_state = now, raw.extraction_state
    doc.http_etag, doc.http_last_modified = raw.etag, raw.last_modified
    doc.processing_status = "coletado"
    session.flush()
    return IngestResult("atualizado", doc)
