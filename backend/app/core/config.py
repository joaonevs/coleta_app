from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./dev.db"
    api_key: str = ""  # vazio => rotas de escrita ficam bloqueadas (fail-closed)
    log_level: str = "INFO"
    scheduler_enabled: bool = False
    scheduler_tick_seconds: int = 60
    default_collect_interval_minutes: int = 360  # 6 horas

    # Coleta
    http_timeout_seconds: float = 15.0
    http_max_bytes: int = 5_000_000
    http_max_redirects: int = 5
    http_user_agent: str = "InteligenciaPublicaBot/0.1 (+contato-configuravel)"
    domain_min_delay_seconds: float = 1.0
    max_items_per_feed: int = 50
    max_urls_per_run: int = 100
    allow_private_hosts: bool = False  # NUNCA habilitar em produção

    # Acesso
    public_read: bool = True  # false: até as rotas de leitura exigem a chave de API

    # Agente de IA (RAG sobre os documentos coletados). 'none' = sem IA generativa (só busca de trechos)
    llm_provider: str = "none"  # none | anthropic | openai_compatible
    llm_api_key: str = ""
    llm_model: str = ""
    llm_base_url: str = ""  # openai_compatible (ex.: http://localhost:11434/v1 para Ollama)
    llm_timeout_seconds: float = 90.0
    llm_max_tokens: int = 1500
    llm_temperature: float = 0.2
    chat_max_history: int = 6
    chat_max_question_chars: int = 2000

    # Ipeadata (API OData oficial)
    ipeadata_base_url: str = "https://www.ipeadata.gov.br/api/odata4"
    ipeadata_page_size: int = 1000
    ipeadata_max_series: int = 100_000
    ipeadata_timeout_seconds: float = 90.0  # páginas grandes do catálogo podem demorar
    ipeadata_max_bytes: int = 40_000_000  # séries longas (ex.: diárias) podem passar do limite geral


@lru_cache
def get_settings() -> Settings:
    return Settings()
