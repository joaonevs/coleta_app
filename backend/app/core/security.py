import hmac
from fastapi import HTTPException, Security, status
from fastapi.security import APIKeyHeader
from app.core.config import get_settings

# Declara o esquema no OpenAPI: o /docs passa a exibir o botão "Authorize".
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False,
                              description="Chave definida em API_KEY no arquivo .env")


def require_api_key(x_api_key: str | None = Security(api_key_header)) -> None:
    """Protege rotas de escrita/administrativas. Sem API_KEY configurada, nega tudo."""
    expected = get_settings().api_key
    if not expected:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "API_KEY não configurada no servidor; operações de escrita desabilitadas.")
    if not x_api_key or not hmac.compare_digest(x_api_key, expected):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Chave de API ausente ou inválida.")


def read_guard(x_api_key: str | None = Security(api_key_header)) -> None:
    """Rotas de leitura: públicas por padrão; com PUBLIC_READ=false exigem a chave de API."""
    if get_settings().public_read:
        return
    require_api_key(x_api_key)
