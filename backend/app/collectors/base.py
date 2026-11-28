from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol


@dataclass
class RawDocument:
    """Documento normalizado produzido por qualquer coletor. Campos desconhecidos ficam None."""
    url: str
    title: str | None = None
    text: str | None = None
    author: str | None = None
    published_at: datetime | None = None
    updated_at: datetime | None = None
    original_id: str | None = None
    language: str | None = None
    extraction_state: str = "ok"  # ok | vazio | falha_parcial
    etag: str | None = None
    last_modified: str | None = None
    links: list[str] = field(default_factory=list)  # links encontrados na página (para rastreamento)
    meta: dict = field(default_factory=dict)


class Collector(Protocol):
    name: str

    def collect(self, url: str, **kw) -> list[RawDocument]: ...
