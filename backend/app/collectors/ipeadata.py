"""Cliente da API OData oficial do Ipeadata (https://www.ipeadata.gov.br/api/odata4/).

Formato das respostas validado com amostras reais (Temas, Metadados, ValoresSerie):
JSON OData v4 com os registros em `value`. Pontos NÃO validados contra o serviço real:
paginação do catálogo ($skip / @odata.nextLink) — tratada de forma defensiva abaixo.
"""
import json
import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Iterator
from urllib.parse import quote, urlsplit
from bs4 import BeautifulSoup
from app.collectors.normalize import normalize_text, parse_date
from app.collectors.safe_fetch import FetchError, SafeFetcher
from app.core.config import get_settings

SERIES_CODE_RE = re.compile(r"^[A-Za-z0-9_\-]{1,100}$")


class IpeadataError(Exception):
    pass


@dataclass
class ThemeRec:
    code: int
    parent_code: int | None
    name: str


@dataclass
class SeriesRec:
    code: str
    name: str | None
    comment: str | None
    base_name: str | None
    source_acronym: str | None
    source_name: str | None
    source_url: str | None
    periodicity: str | None
    unit: str | None
    multiplier: str | None
    status: str | None
    theme_code: int | None
    country_code: str | None
    is_numeric: bool | None
    provider_updated_at: datetime | None


@dataclass
class ValueRec:
    ref_date: date
    value: float | None
    territory_level: str
    territory_code: str


def _loads(content: bytes) -> dict:
    try:
        data = json.loads(content.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise IpeadataError(f"Resposta não é JSON válido: {e}") from e
    if not isinstance(data, dict):
        raise IpeadataError("Resposta JSON inesperada (esperado objeto OData).")
    return data


def _rows(data: dict) -> list[dict]:
    if "value" in data:
        if not isinstance(data["value"], list):
            raise IpeadataError("Campo 'value' não é uma lista.")
        return data["value"]
    return [data] if "SERCODIGO" in data or "TEMCODIGO" in data else []


def _plain(html: str | None) -> str | None:
    """Comentários vêm com HTML (ex.: <a href>). Guardamos só texto puro."""
    if not html:
        return None
    text = BeautifulSoup(html, "html.parser").get_text(" ")
    return normalize_text(re.sub(r"\s+", " ", text)) or None


def _int(v) -> int | None:
    try:
        return int(v) if v is not None and v != "" else None
    except (TypeError, ValueError):
        return None


def parse_themes(data: dict) -> list[ThemeRec]:
    out = []
    for r in _rows(data):
        code = _int(r.get("TEMCODIGO"))
        if code is None or not r.get("TEMNOME"):
            continue
        out.append(ThemeRec(code, _int(r.get("TEMCODIGO_PAI")), normalize_text(r["TEMNOME"])))
    return out


def parse_series(data: dict) -> list[SeriesRec]:
    out = []
    for r in _rows(data):
        code = r.get("SERCODIGO")
        if not code or not SERIES_CODE_RE.match(str(code)):
            continue
        out.append(SeriesRec(
            code=str(code), name=normalize_text(r.get("SERNOME")) or None,
            comment=_plain(r.get("SERCOMENTARIO")),
            base_name=r.get("BASNOME") or None, source_acronym=r.get("FNTSIGLA") or None,
            source_name=r.get("FNTNOME") or None, source_url=r.get("FNTURL") or None,
            periodicity=r.get("PERNOME") or None, unit=r.get("UNINOME") or None,
            multiplier=r.get("MULNOME") or None, status=r.get("SERSTATUS") or None,
            theme_code=_int(r.get("TEMCODIGO")), country_code=r.get("PAICODIGO") or None,
            is_numeric=r.get("SERNUMERICA") if isinstance(r.get("SERNUMERICA"), bool) else None,
            provider_updated_at=parse_date(r.get("SERATUALIZACAO"))))
    return out


def parse_values(data: dict) -> tuple[list[ValueRec], int]:
    """Retorna (pontos, descartados). A data é a LITERAL do registro (primeiros 10 caracteres):
    não se converte fuso (o provedor alterna -02:00/-03:00) nem se aplica faixa de plausibilidade
    (as séries começam antes de 1990)."""
    out, skipped = [], 0
    for r in _rows(data):
        try:
            d = date.fromisoformat(str(r["VALDATA"])[:10])
        except (KeyError, ValueError, TypeError):
            skipped += 1
            continue
        v = r.get("VALVALOR")
        if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float))):
            skipped += 1
            continue
        out.append(ValueRec(d, None if v is None else float(v), r.get("NIVNOME") or "",
                            str(r.get("TERCODIGO") or "")))
    return out, skipped


class IpeadataClient:
    def __init__(self, fetcher: SafeFetcher, base_url: str | None = None):
        self.s = get_settings()
        self.fetcher = fetcher
        self.base = (base_url or self.s.ipeadata_base_url).rstrip("/")
        self._orderby = True
        self.duplicate_rows = 0  # registros repetidos entre páginas (sinal de ordem instável)

    def _get(self, url: str) -> dict:
        try:
            res = self.fetcher.fetch(url, max_bytes=self.s.ipeadata_max_bytes,
                                     timeout=self.s.ipeadata_timeout_seconds)
        except FetchError as e:
            raise IpeadataError(f"Falha ao consultar {url}: {e}") from e
        return _loads(res.content)

    def themes(self) -> list[ThemeRec]:
        return parse_themes(self._get(f"{self.base}/Temas"))

    def series_pages(self, page_size: int | None = None, max_series: int | None = None) -> Iterator[list[SeriesRec]]:
        """Percorre o catálogo. Segue `@odata.nextLink` (somente no mesmo host) quando existe; caso
        contrário usa $top/$skip, avançando pelo nº de registros recebidos (o servidor pode limitar o
        tamanho da página) até receber uma página vazia. Se o servidor ignorar $skip (mesma página
        repetida), interrompe com erro em vez de entrar em laço."""
        size = page_size or self.s.ipeadata_page_size
        limit = max_series or self.s.ipeadata_max_series
        total, skip, prev_first, seen_codes = 0, 0, None, set()
        url = None
        while total < limit:
            if url is None:
                order = "&$orderby=SERCODIGO" if self._orderby else ""
                top = min(size, limit - total)  # não pede mais do que o necessário
                url = f"{self.base}/Metadados?$top={top}&$skip={skip}{order}"
            try:
                data = self._get(url)
            except IpeadataError:
                if self._orderby and skip == 0:
                    # Este servidor responde "An error has occurred." (erro genérico, possivelmente 5xx)
                    # a opções OData que não suporta (ex.: /$count). Qualquer falha na 1ª página com
                    # $orderby => tenta sem ele; se falhar de novo, o erro é propagado.
                    self._orderby, url = False, None
                    continue
                raise
            recs = parse_series(data)
            raw_count = len(_rows(data))
            if raw_count == 0:
                return
            first = recs[0].code if recs else None
            if prev_first is not None and first is not None and first == prev_first:
                raise IpeadataError("O servidor ignorou o parâmetro $skip (página repetida); paginação "
                                    "do catálogo não suportada. Interrompido para evitar laço infinito.")
            prev_first = first
            for r in recs:
                if r.code in seen_codes:
                    self.duplicate_rows += 1
                seen_codes.add(r.code)
            yield recs[: max(0, limit - total)]
            total += len(recs)
            skip += raw_count
            nxt = data.get("@odata.nextLink")
            if nxt:
                if urlsplit(nxt).hostname != urlsplit(self.base).hostname:
                    raise IpeadataError("nextLink aponta para outro host; recusado.")
                url = nxt
            else:
                url = None

    def values(self, code: str) -> tuple[list[ValueRec], int]:
        if not SERIES_CODE_RE.match(code):
            raise IpeadataError(f"Código de série inválido: {code!r}")
        data = self._get(f"{self.base}/ValoresSerie(SERCODIGO='{quote(code)}')")
        return parse_values(data)
