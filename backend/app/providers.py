"""Registro de provedores de séries estatísticas.

Para plugar uma nova fonte de dados numéricos:
  1. escreva um conector que grave nas tabelas genéricas `statistical_series`/`series_values`
     com `provider="<id>"` e códigos prefixados `"<id>:<código nativo>"` (evita colisão entre
     provedores; o Ipeadata, o primeiro, mantém os códigos sem prefixo);
  2. registre aqui o rótulo e como montar a URL de citação de uma série.
Fontes de TEXTO (notícias, diários oficiais) não precisam disso: cadastre-as como `sources`.
"""
from dataclasses import dataclass
from typing import Callable
from app.core.config import get_settings


@dataclass(frozen=True)
class ProviderInfo:
    key: str
    label: str
    citation_url: Callable[[str], str]  # código da série -> URL verificável dos dados


def _ipeadata_url(code: str) -> str:
    return f"{get_settings().ipeadata_base_url.rstrip('/')}/ValoresSerie(SERCODIGO='{code}')"


PROVIDERS: dict[str, ProviderInfo] = {
    "ipeadata": ProviderInfo("ipeadata", "Ipeadata", _ipeadata_url),
}


def register_provider(info: ProviderInfo) -> None:
    PROVIDERS[info.key] = info


def provider_label(key: str) -> str:
    return PROVIDERS[key].label if key in PROVIDERS else key


def citation_url(series) -> str | None:
    """URL de citação da série; None se o provedor não estiver registrado e a série não tiver URL."""
    info = PROVIDERS.get(series.provider)
    if info:
        return info.citation_url(series.code)
    url = (series.source_url or "").strip()
    if not url:
        return None
    return url if url.startswith(("http://", "https://")) else f"https://{url}"
