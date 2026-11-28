"""Modelos relacionais. JSON só para metadados variáveis; campos estruturais são tipados."""
from datetime import date, datetime
from sqlalchemy import (JSON, false, func, select, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, String,
                        Text, UniqueConstraint)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, column_property, mapped_column, relationship
from app.db.base import Base, TimestampMixin

JSONType = JSON().with_variant(JSONB(), "postgresql")

# Enumerações como strings validadas na camada de aplicação (migrações mais simples).
SPHERES = ("federal", "estadual", "municipal", "privada", "outra")
SOURCE_TYPES = ("rss", "html", "api", "sitemap", "outro")
CLAIM_STATUSES = ("nao_verificada", "corroborada", "contradita", "parcialmente_corroborada",
                  "fora_de_contexto", "desatualizada", "inconclusiva", "aguardando_revisao")
EVIDENCE_RELATIONS = ("apoio", "contradicao", "contexto")


class Source(Base, TimestampMixin):
    __tablename__ = "sources"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    url: Mapped[str] = mapped_column(String(2048), unique=True)
    domain: Mapped[str] = mapped_column(String(255), index=True)
    source_type: Mapped[str] = mapped_column(String(20), default="html")
    sphere: Mapped[str] = mapped_column(String(20), default="outra")
    publisher: Mapped[str | None] = mapped_column(String(255))
    # operacional: não é um atestado de veracidade das afirmações da fonte
    validation_status: Mapped[str] = mapped_column(String(20), default="nao_validada")
    validation_note: Mapped[str | None] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    collect_interval_minutes: Mapped[int] = mapped_column(Integer, default=360)
    last_collected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0)
    meta: Mapped[dict | None] = mapped_column(JSONType)
    documents: Mapped[list["Document"]] = relationship(back_populates="source")


class Search(Base, TimestampMixin):
    __tablename__ = "searches"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), unique=True)
    terms: Mapped[list] = mapped_column(JSONType)
    description: Mapped[str | None] = mapped_column(Text)
    monitoring: Mapped[bool] = mapped_column(Boolean, default=True)
    interval_minutes: Mapped[int] = mapped_column(Integer, default=360)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Document(Base, TimestampMixin):
    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int | None] = mapped_column(ForeignKey("sources.id"), index=True)
    original_id: Mapped[str | None] = mapped_column(String(512))
    title: Mapped[str | None] = mapped_column(String(1024))
    url: Mapped[str] = mapped_column(String(2048))
    canonical_url: Mapped[str] = mapped_column(String(2048), unique=True)
    author: Mapped[str | None] = mapped_column(String(512))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    text: Mapped[str | None] = mapped_column(Text)
    content_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    duplicate_of_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id"))
    processing_status: Mapped[str] = mapped_column(String(20), default="coletado")
    extraction_state: Mapped[str] = mapped_column(String(20), default="ok")
    http_etag: Mapped[str | None] = mapped_column(String(255))
    http_last_modified: Mapped[str | None] = mapped_column(String(255))
    meta: Mapped[dict | None] = mapped_column(JSONType)
    source: Mapped[Source | None] = relationship(back_populates="documents")
    versions: Mapped[list["DocumentVersion"]] = relationship(
        back_populates="document", order_by="DocumentVersion.captured_at")


class DocumentVersion(Base):
    __tablename__ = "document_versions"
    __table_args__ = (UniqueConstraint("document_id", "content_hash"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    title: Mapped[str | None] = mapped_column(String(1024))
    text: Mapped[str | None] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64))
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    document: Mapped[Document] = relationship(back_populates="versions")


class Claim(Base, TimestampMixin):
    __tablename__ = "claims"
    __table_args__ = (UniqueConstraint("document_id", "text_hash"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    text: Mapped[str] = mapped_column(Text)
    text_hash: Mapped[str] = mapped_column(String(64))
    context: Mapped[str | None] = mapped_column(Text)
    topic: Mapped[str | None] = mapped_column(String(255))
    attributed_to: Mapped[str | None] = mapped_column(String(512))
    extraction_method: Mapped[str] = mapped_column(String(30), default="manual")
    high_impact: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(30), default="nao_verificada", index=True)
    status_explanation: Mapped[str | None] = mapped_column(Text)
    evidence_strength: Mapped[float | None] = mapped_column(Float)  # operacional, NÃO é probabilidade
    analyzed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence: Mapped[list["Evidence"]] = relationship(back_populates="claim", cascade="all, delete-orphan")


class Evidence(Base):
    __tablename__ = "evidence"
    __table_args__ = (UniqueConstraint("claim_id", "url", "excerpt_hash"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    claim_id: Mapped[int] = mapped_column(ForeignKey("claims.id", ondelete="CASCADE"), index=True)
    document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id"))
    source_id: Mapped[int | None] = mapped_column(ForeignKey("sources.id"))
    url: Mapped[str] = mapped_column(String(2048))
    domain: Mapped[str] = mapped_column(String(255))
    excerpt: Mapped[str] = mapped_column(Text)
    excerpt_hash: Mapped[str] = mapped_column(String(64))
    relation: Mapped[str] = mapped_column(String(20))
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    # Origem dos DADOS (ex.: "IBGE"). Evidências com a mesma origem NÃO são independentes entre si,
    # mesmo vindo de sites diferentes (um agregador republica o dado do órgão original).
    origin: Mapped[str | None] = mapped_column(String(255))
    registered_by: Mapped[str] = mapped_column(String(100), default="api")
    registered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    claim: Mapped[Claim] = relationship(back_populates="evidence")


class Run(Base):
    """Execuções de descoberta, coleta e verificação (histórico, erros e resultados)."""
    __tablename__ = "runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20), index=True)
    status: Mapped[str] = mapped_column(String(20), default="pendente", index=True)
    params: Mapped[dict | None] = mapped_column(JSONType)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    items_found: Mapped[int] = mapped_column(Integer, default=0)
    items_new: Mapped[int] = mapped_column(Integer, default=0)
    items_updated: Mapped[int] = mapped_column(Integer, default=0)
    items_unchanged: Mapped[int] = mapped_column(Integer, default=0)
    items_failed: Mapped[int] = mapped_column(Integer, default=0)
    errors: Mapped[list | None] = mapped_column(JSONType)
    result: Mapped[dict | None] = mapped_column(JSONType)
    progress: Mapped[float | None] = mapped_column(Float)  # 0-100; None = indeterminado
    progress_label: Mapped[str | None] = mapped_column(String(255))
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())


class ReviewTask(Base, TimestampMixin):
    __tablename__ = "review_tasks"
    id: Mapped[int] = mapped_column(primary_key=True)
    claim_id: Mapped[int] = mapped_column(ForeignKey("claims.id", ondelete="CASCADE"), index=True)
    reason: Mapped[str] = mapped_column(Text)
    priority: Mapped[int] = mapped_column(Integer, default=5)
    status: Mapped[str] = mapped_column(String(20), default="pendente", index=True)
    reviewer: Mapped[str | None] = mapped_column(String(255))
    decision: Mapped[str | None] = mapped_column(String(30))
    justification: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Theme(Base):
    """Temas do Ipeadata. `parent_code` NÃO é chave estrangeira: a API referencia pais que não
    constam na própria lista de temas, e não inventamos nomes para eles."""
    __tablename__ = "themes"
    code: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    parent_code: Mapped[int | None] = mapped_column(Integer, index=True)
    name: Mapped[str] = mapped_column(String(255))
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class StatSeries(Base):
    """Catálogo de séries estatísticas (metadados) de um provedor de dados abertos."""
    __tablename__ = "statistical_series"
    code: Mapped[str] = mapped_column(String(100), primary_key=True)
    provider: Mapped[str] = mapped_column(String(30), default="ipeadata")
    name: Mapped[str | None] = mapped_column(String(1024))
    comment: Mapped[str | None] = mapped_column(Text)  # texto puro (HTML removido)
    base_name: Mapped[str | None] = mapped_column(String(100), index=True)
    source_acronym: Mapped[str | None] = mapped_column(String(255))
    source_name: Mapped[str | None] = mapped_column(String(1024))
    source_url: Mapped[str | None] = mapped_column(String(1024))
    periodicity: Mapped[str | None] = mapped_column(String(50))
    unit: Mapped[str | None] = mapped_column(String(255))
    multiplier: Mapped[str | None] = mapped_column(String(50))
    status: Mapped[str | None] = mapped_column(String(5))  # A = ativa, I = inativa
    theme_code: Mapped[int | None] = mapped_column(Integer, index=True)
    country_code: Mapped[str | None] = mapped_column(String(10))
    is_numeric: Mapped[bool | None] = mapped_column(Boolean)
    provider_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    values_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    values_provider_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    values_count: Mapped[int] = mapped_column(Integer, default=0)


class SeriesValue(Base):
    """Pontos de uma série. `ref_date` é a data literal informada (sem conversão de fuso).
    Nível/território ficam como '' para séries nacionais (permite a restrição de unicidade)."""
    __tablename__ = "series_values"
    __table_args__ = (UniqueConstraint("series_code", "ref_date", "territory_level", "territory_code"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    series_code: Mapped[str] = mapped_column(ForeignKey("statistical_series.code", ondelete="CASCADE"), index=True)
    ref_date: Mapped[date] = mapped_column(Date)
    territory_level: Mapped[str] = mapped_column(String(50), default="")
    territory_code: Mapped[str] = mapped_column(String(50), default="")
    value: Mapped[float | None] = mapped_column(Float)  # None = ponto sem valor informado


class ChatSession(Base, TimestampMixin):
    __tablename__ = "chat_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(255), default="Nova conversa")
    messages: Mapped[list["ChatMessage"]] = relationship(
        back_populates="session", cascade="all, delete-orphan", order_by="ChatMessage.id")


class ChatMessage(Base):
    """Mensagens do assistente. Para as respostas, guarda citações, sugestões e metadados de auditoria
    (modo, modelo, versão do prompt, trechos consultados, uso de tokens)."""
    __tablename__ = "chat_messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("chat_sessions.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(10))  # user | assistant
    content: Mapped[str] = mapped_column(Text)
    citations: Mapped[list | None] = mapped_column(JSONType)
    suggestions: Mapped[list | None] = mapped_column(JSONType)
    meta: Mapped[dict | None] = mapped_column(JSONType)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    session: Mapped[ChatSession] = relationship(back_populates="messages")


Index("ix_documents_published", Document.published_at)

# nº de documentos por fonte (somente leitura; calculado no banco)
Source.documents_count = column_property(
    select(func.count(Document.id)).where(Document.source_id == Source.id).correlate_except(Document).scalar_subquery())
