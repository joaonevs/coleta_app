"""Clientes de modelos de linguagem (sem SDKs: só HTTP). A URL/chave vêm da configuração do operador
(não de conteúdo coletado), por isso não passam pela proteção SSRF, que existe para URLs não confiáveis."""
from dataclasses import dataclass, field
import httpx
from app.core.config import Settings


class LLMError(Exception):
    pass


@dataclass
class LLMResult:
    text: str
    model: str
    usage: dict = field(default_factory=dict)


class _Base:
    name = "base"

    def __init__(self, api_key: str, model: str, base_url: str, timeout: float, temperature: float,
                 client: httpx.Client | None = None):
        self.api_key, self.model, self.base_url = api_key, model, base_url.rstrip("/")
        self.temperature = temperature
        self.client = client or httpx.Client(timeout=timeout)

    def _post(self, url: str, headers: dict, body: dict) -> dict:
        try:
            r = self.client.post(url, headers=headers, json=body)
            if r.status_code == 400 and "temperature" in r.text.lower() and "temperature" in body:
                body = {k: v for k, v in body.items() if k != "temperature"}  # modelo não aceita o parâmetro
                r = self.client.post(url, headers=headers, json=body)
        except httpx.HTTPError as e:
            raise LLMError(f"Falha de rede ao chamar o modelo: {type(e).__name__}") from e
        if r.status_code >= 400:
            # nunca incluir cabeçalhos/chave na mensagem
            raise LLMError(f"O provedor respondeu HTTP {r.status_code}: {r.text[:200]}")
        try:
            return r.json()
        except ValueError as e:
            raise LLMError("Resposta do modelo não é JSON.") from e


class AnthropicClient(_Base):
    name = "anthropic"

    def complete(self, system: str, messages: list[dict], max_tokens: int) -> LLMResult:
        body = {"model": self.model, "max_tokens": max_tokens, "system": system, "messages": messages,
                "temperature": self.temperature}
        data = self._post(f"{self.base_url}/v1/messages",
                          {"x-api-key": self.api_key, "anthropic-version": "2023-06-01",
                           "content-type": "application/json"}, body)
        try:
            text = "".join(b.get("text", "") for b in data["content"] if b.get("type") == "text")
        except (KeyError, TypeError) as e:
            raise LLMError("Formato inesperado na resposta do modelo.") from e
        u = data.get("usage") or {}
        return LLMResult(text, data.get("model", self.model),
                         {"input_tokens": u.get("input_tokens"), "output_tokens": u.get("output_tokens")})


class OpenAICompatibleClient(_Base):
    name = "openai_compatible"

    def complete(self, system: str, messages: list[dict], max_tokens: int) -> LLMResult:
        body = {"model": self.model, "max_tokens": max_tokens, "temperature": self.temperature,
                "messages": [{"role": "system", "content": system}, *messages]}
        headers = {"content-type": "application/json"}
        if self.api_key:
            headers["authorization"] = f"Bearer {self.api_key}"
        data = self._post(f"{self.base_url}/chat/completions", headers, body)
        try:
            text = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as e:
            raise LLMError("Formato inesperado na resposta do modelo.") from e
        u = data.get("usage") or {}
        return LLMResult(text, data.get("model", self.model),
                         {"input_tokens": u.get("prompt_tokens"), "output_tokens": u.get("completion_tokens")})


def get_llm(s: Settings, client: httpx.Client | None = None):
    """None quando não há IA configurada (o agente cai no modo de busca de trechos)."""
    if s.llm_provider == "anthropic" and s.llm_api_key and s.llm_model:
        return AnthropicClient(s.llm_api_key, s.llm_model, s.llm_base_url or "https://api.anthropic.com",
                               s.llm_timeout_seconds, s.llm_temperature, client)
    if s.llm_provider == "openai_compatible" and s.llm_model and s.llm_base_url:
        return OpenAICompatibleClient(s.llm_api_key, s.llm_model, s.llm_base_url, s.llm_timeout_seconds,
                                      s.llm_temperature, client)
    return None
