"""Fetcher com proteção contra SSRF: valida esquema, resolve DNS, bloqueia IPs não públicos,
segue redirecionamentos manualmente (revalidando cada salto) e limita tamanho/tempo.

Limitação conhecida: há uma janela entre a resolução DNS da validação e a conexão do httpx
(DNS rebinding). Em produção, complemente com egress firewall bloqueando redes privadas.
"""
import ipaddress
import socket
import time
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlsplit
import httpx
from app.core.config import get_settings


class UnsafeURLError(Exception):
    pass


class FetchError(Exception):
    pass


class OffsiteRedirectError(FetchError):
    """Redirecionamento para um host fora do permitido (nenhuma requisição é feita a ele)."""


@dataclass
class FetchResult:
    url: str
    status_code: int
    content: bytes
    content_type: str | None
    headers: dict = field(default_factory=dict)
    not_modified: bool = False


def _ip_blocked(ip: ipaddress._BaseAddress) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast
            or ip.is_reserved or ip.is_unspecified
            or (isinstance(ip, ipaddress.IPv4Address) and ip in ipaddress.ip_network("100.64.0.0/10")))


def default_resolver(host: str, port: int) -> list[str]:
    return list({ai[4][0] for ai in socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)})


def validate_url(url: str, resolver=default_resolver, allow_private: bool = False) -> str:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise UnsafeURLError(f"Esquema não permitido: {parts.scheme!r}")
    if not parts.hostname:
        raise UnsafeURLError("URL sem host.")
    if parts.username or parts.password:
        raise UnsafeURLError("Credenciais embutidas na URL não são permitidas.")
    host = parts.hostname
    port = parts.port or (443 if parts.scheme == "https" else 80)
    try:  # host literal em IP
        ips = [str(ipaddress.ip_address(host))]
    except ValueError:
        try:
            ips = resolver(host, port)
        except socket.gaierror as e:
            raise FetchError(f"Falha de DNS para {host}: {e}") from e
    if not ips:
        raise FetchError(f"Sem endereços para {host}")
    if not allow_private:
        for ip in ips:
            if _ip_blocked(ipaddress.ip_address(ip)):
                raise UnsafeURLError(f"Destino bloqueado (endereço não público): {host} -> {ip}")
    return url


class SafeFetcher:
    def __init__(self, client: httpx.Client | None = None, resolver=default_resolver,
                 sleep=time.sleep, clock=time.monotonic):
        s = get_settings()
        self.s = s
        self.client = client or httpx.Client(
            timeout=s.http_timeout_seconds, follow_redirects=False,
            headers={"User-Agent": s.http_user_agent})
        self.resolver = resolver
        self._last_hit: dict[str, float] = {}
        self._sleep, self._clock = sleep, clock

    def _throttle(self, host: str) -> None:
        wait = self.s.domain_min_delay_seconds - (self._clock() - self._last_hit.get(host, -1e9))
        if wait > 0:
            self._sleep(wait)
        self._last_hit[host] = self._clock()

    def fetch(self, url: str, etag: str | None = None, last_modified: str | None = None,
              retries: int = 2, allow_host=None, max_bytes: int | None = None,
              timeout: float | None = None) -> FetchResult:
        """`allow_host(hostname) -> bool` (opcional) restringe para onde redirecionamentos podem ir."""
        current = url
        for _ in range(self.s.http_max_redirects + 1):
            validate_url(current, self.resolver, self.s.allow_private_hosts)
            resp = self._get_with_retry(current, etag, last_modified, retries, max_bytes, timeout)
            if resp.status_code in (301, 302, 303, 307, 308):
                loc = resp.headers.get("location")
                if not loc:
                    raise FetchError("Redirecionamento sem Location.")
                nxt = urljoin(current, loc)
                nxt_host = urlsplit(nxt).hostname or ""
                if allow_host and not allow_host(nxt_host):
                    raise OffsiteRedirectError(
                        f"Redirecionamento para fora dos domínios permitidos: {nxt_host}")
                current = nxt
                continue
            return resp
        raise FetchError("Redirecionamentos em excesso.")

    def _get_with_retry(self, url, etag, last_modified, retries, max_bytes=None, timeout=None) -> FetchResult:
        limit = max_bytes or self.s.http_max_bytes
        host = urlsplit(url).hostname or ""
        headers = {}
        if etag:
            headers["If-None-Match"] = etag
        if last_modified:
            headers["If-Modified-Since"] = last_modified
        last_err: Exception | None = None
        for attempt in range(retries + 1):
            self._throttle(host)
            try:
                kw = {"timeout": timeout} if timeout else {}  # sem valor: usa o padrão do cliente
                with self.client.stream("GET", url, headers=headers, **kw) as r:
                    if r.status_code == 304:
                        return FetchResult(url, 304, b"", None, dict(r.headers), not_modified=True)
                    if r.status_code in (301, 302, 303, 307, 308):
                        return FetchResult(url, r.status_code, b"", None, dict(r.headers))
                    if r.status_code in (429, 500, 502, 503, 504):
                        raise FetchError(f"HTTP {r.status_code}")
                    if r.status_code >= 400:
                        raise FetchError(f"HTTP {r.status_code} em {url}")
                    buf = bytearray()
                    for chunk in r.iter_bytes():
                        buf.extend(chunk)
                        if len(buf) > limit:
                            raise FetchError(f"Resposta excede {limit} bytes.")
                    return FetchResult(url, r.status_code, bytes(buf),
                                       r.headers.get("content-type"), dict(r.headers))
            except (httpx.TimeoutException, httpx.TransportError, FetchError) as e:
                last_err = e
                if isinstance(e, FetchError) and "HTTP 4" in str(e) and "429" not in str(e):
                    raise  # 4xx não recuperável
                if "excede" in str(e):
                    raise
                if attempt < retries:
                    self._sleep(min(2 ** attempt, 8))
        raise FetchError(f"Falha após {retries + 1} tentativas: {last_err}")
