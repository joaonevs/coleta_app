import re
from datetime import date, datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator

Sphere = Literal["federal", "estadual", "municipal", "privada", "outra"]
SourceType = Literal["rss", "html", "api", "sitemap", "outro"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class CrawlConfig(BaseModel):
    """Rastreamento: segue links a partir da URL da fonte, dentro do mesmo site e dos domínios permitidos."""
    max_depth: int = Field(default=1, ge=0, le=5, description="Níveis de links a seguir (0 = só a página inicial)")
    max_pages: int = Field(default=20, ge=1, le=500, description="Máximo de páginas por coleta")
    path_prefix: str | None = Field(default=None, max_length=200,
                                    description="Só segue links cujo caminho comece assim (ex.: /noticias)")
    allowed_domains: list[str] = Field(default_factory=list, max_length=20,
                                       description="Domínios extras permitidos (incluem subdomínios). Ex.: ['ipea.gov.br']")
    scan_scripts: bool = Field(default=False,
                               description="Procura URLs de páginas citadas dentro de scripts (menus montados em JavaScript). Heurístico.")

    @field_validator("allowed_domains")
    @classmethod
    def clean_domains(cls, v):
        out = []
        for d in v:
            d = d.strip().lower().removeprefix("www.")
            if not re.fullmatch(r"[a-z0-9]([a-z0-9.-]*[a-z0-9])?\.[a-z]{2,}", d):
                raise ValueError(f"Domínio inválido: {d!r} (informe só o nome, ex.: ipea.gov.br)")
            out.append(d)
        return out


class SourceIn(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    url: HttpUrl
    source_type: SourceType = "html"
    sphere: Sphere = "outra"
    publisher: str | None = Field(default=None, max_length=255)
    collect_interval_minutes: int = Field(default=360, ge=15, le=60 * 24 * 30)
    active: bool = True
    crawl: CrawlConfig | None = None

    @model_validator(mode="after")
    def crawl_only_html(self):
        if self.crawl and self.source_type != "html":
            raise ValueError("'crawl' só se aplica a fontes do tipo 'html'.")
        return self


class SourcePatch(BaseModel):
    name: str | None = None
    sphere: Sphere | None = None
    publisher: str | None = None
    collect_interval_minutes: int | None = Field(default=None, ge=15, le=60 * 24 * 30)
    active: bool | None = None
    crawl: CrawlConfig | None = None


class SourceOut(ORM):
    id: int; name: str; url: str; domain: str; source_type: str; sphere: str
    publisher: str | None; validation_status: str; validation_note: str | None
    active: bool; collect_interval_minutes: int; last_collected_at: datetime | None
    consecutive_failures: int; created_at: datetime; meta: dict | None = None
    documents_count: int = 0


class SearchIn(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    terms: list[str] = Field(min_length=1, max_length=30)
    description: str | None = None
    monitoring: bool = True
    interval_minutes: int = Field(default=360, ge=15, le=60 * 24 * 30)

    @field_validator("terms")
    @classmethod
    def clean(cls, v):
        v = [t.strip() for t in v if t and t.strip()]
        if not v or any(len(t) > 200 for t in v):
            raise ValueError("Termos vazios ou muito longos.")
        return v


class SearchPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=255)
    terms: list[str] | None = Field(default=None, min_length=1, max_length=30)
    description: str | None = None
    monitoring: bool | None = None
    interval_minutes: int | None = Field(default=None, ge=15, le=60 * 24 * 30)


class SearchOut(ORM):
    id: int; name: str; terms: list[str]; description: str | None; monitoring: bool
    interval_minutes: int; last_run_at: datetime | None; created_at: datetime


class DocumentOut(ORM):
    id: int; source_id: int | None; title: str | None; url: str; canonical_url: str
    author: str | None; published_at: datetime | None; collected_at: datetime
    content_hash: str | None; duplicate_of_id: int | None; processing_status: str
    extraction_state: str


class VersionOut(ORM):
    id: int; content_hash: str; captured_at: datetime; title: str | None


class VersionDetail(VersionOut):
    text: str | None


class DocumentDetail(DocumentOut):
    text: str | None
    meta: dict | None
    versions: list[VersionOut] = []


class Page(BaseModel):
    total: int
    items: list


class DiscoveryRunIn(BaseModel):
    search_id: int | None = None
    terms: list[str] | None = None


class CollectionRunIn(BaseModel):
    source_ids: list[int] | None = None


class RunOut(ORM):
    id: int; kind: str; status: str; params: dict | None; created_at: datetime
    started_at: datetime | None; finished_at: datetime | None; attempts: int
    items_found: int; items_new: int; items_updated: int; items_unchanged: int
    items_failed: int; errors: list | None; result: dict | None
    progress: float | None = None; progress_label: str | None = None; cancel_requested: bool = False


class ClaimIn(BaseModel):
    document_id: int
    text: str = Field(min_length=10, max_length=2000)
    context: str | None = None
    topic: str | None = None
    attributed_to: str | None = None
    high_impact: bool = False


class EvidenceIn(BaseModel):
    url: HttpUrl
    excerpt: str = Field(min_length=5, max_length=5000)
    relation: Literal["apoio", "contradicao", "contexto"]
    is_primary: bool = False
    document_id: int | None = None
    origin: str | None = Field(default=None, max_length=255,
                               description="Origem dos dados (ex.: IBGE). Mesma origem = não independentes.")
    registered_by: str = "api"


class EvidenceOut(ORM):
    id: int; claim_id: int; document_id: int | None; url: str; domain: str; excerpt: str
    relation: str; is_primary: bool; origin: str | None = None; registered_at: datetime


class ClaimOut(ORM):
    id: int; document_id: int; text: str; context: str | None; topic: str | None
    attributed_to: str | None; extraction_method: str; high_impact: bool; status: str
    status_explanation: str | None; evidence_strength: float | None
    analyzed_at: datetime | None; created_at: datetime


class ReviewOut(ORM):
    id: int; claim_id: int; reason: str; priority: int; status: str; reviewer: str | None
    decision: str | None; justification: str | None; decided_at: datetime | None


class ReviewDecisionIn(BaseModel):
    reviewer: str = Field(min_length=2, max_length=255)
    decision: str
    justification: str = Field(min_length=10)


# ---------- Ipeadata ----------
class IpeadataSyncIn(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [
        {"scope": "catalogo"},
        {"scope": "valores", "series_codes": ["PRECOS12_IPCA12"]},
        {"scope": "valores", "theme_codes": [7], "max_series": 20},
    ]})
    scope: Literal["catalogo", "valores"] = "catalogo"
    series_codes: list[str] | None = Field(default=None, max_length=500)
    theme_codes: list[int] | None = Field(default=None, max_length=100)
    only_stale: bool = True
    max_series: int | None = Field(default=None, ge=1, le=500)

    @field_validator("series_codes")
    @classmethod
    def valid_codes(cls, v):
        if v is None:
            return v
        for c in v:
            if not re.fullmatch(r"[A-Za-z0-9_\-]{1,100}", c):
                raise ValueError(f"Código de série inválido: {c!r}")
        return v

    @model_validator(mode="after")
    def values_need_selection(self):
        if self.scope == "valores" and not (self.series_codes or self.theme_codes):
            raise ValueError("Para scope='valores', informe series_codes ou theme_codes.")
        return self


class ThemeOut(ORM):
    code: int; parent_code: int | None; name: str
    parent_known: bool = True; series_count: int = 0


class SeriesOut(ORM):
    code: str; provider: str = "ipeadata"; name: str | None; comment: str | None; base_name: str | None
    source_acronym: str | None; source_name: str | None; source_url: str | None
    periodicity: str | None; unit: str | None; multiplier: str | None; status: str | None
    theme_code: int | None; country_code: str | None; is_numeric: bool | None
    provider_updated_at: datetime | None; synced_at: datetime
    values_synced_at: datetime | None; values_count: int
    api_url: str | None = None


class ValueOut(ORM):
    ref_date: date; value: float | None; territory_level: str; territory_code: str


class SeriesEvidenceIn(BaseModel):
    """Registra como evidência o valor de uma série sincronizada em um período."""
    model_config = ConfigDict(json_schema_extra={"examples": [
        {"series_code": "PRECOS12_IPCA12", "period": "2026-09", "claimed_value": 7695.82},
        {"series_code": "PRECOS12_IPCA12", "period": "2026-09-01", "relation": "auto", "is_primary": False}]})
    series_code: str = Field(pattern=r"^[A-Za-z0-9_:.\-]{1,100}$")
    period: str = Field(pattern=r"^\d{4}(-\d{2}(-\d{2})?)?$", description="AAAA, AAAA-MM ou AAAA-MM-DD")
    claimed_value: float | None = Field(default=None, description="Valor citado na afirmação (para comparar)")
    tolerance_pct: float = Field(default=0.5, ge=0, le=50, description="Tolerância relativa da comparação, em %")
    relation: Literal["auto", "apoio", "contradicao", "contexto"] = "auto"
    is_primary: bool = Field(default=False, description="true só se o provedor for o órgão que produz o dado")
    territory_level: str | None = None
    territory_code: str | None = None
