import os
os.environ["API_KEY"] = "test-key"
os.environ["DOMAIN_MIN_DELAY_SECONDS"] = "0"
import httpx
import pytest
from fastapi.testclient import TestClient
from app.collectors.safe_fetch import SafeFetcher
from app.core.config import get_settings
from app.db.base import Base
from app.main import create_app

get_settings.cache_clear()
AUTH = {"X-API-Key": "test-key"}
PUBLIC_IP = "93.184.216.34"


def public_resolver(host, port):
    return {"localhost.test": ["127.0.0.1"], "metadata.test": ["169.254.169.254"],
            "internal.test": ["10.0.0.5"]}.get(host, [PUBLIC_IP])


class FakeWeb:
    """Web falsa: mapeia URL -> (status, corpo, headers) ou exceção."""
    def __init__(self):
        self.routes: dict[str, object] = {}
        self.calls: list[str] = []

    def add(self, url, body=b"", status=200, ctype="text/html; charset=utf-8", headers=None):
        if isinstance(body, str):
            body = body.encode()
        self.routes[url] = (status, body, {"content-type": ctype, **(headers or {})})

    def fail(self, url, exc):
        self.routes[url] = exc

    def handler(self, request: httpx.Request):
        url = str(request.url)
        self.calls.append(url)
        r = self.routes.get(url)
        if r is None:
            return httpx.Response(404, content=b"nf")
        if isinstance(r, Exception):
            raise r
        status, body, headers = r
        return httpx.Response(status, content=body, headers=headers)

    def fetcher(self):
        client = httpx.Client(transport=httpx.MockTransport(self.handler), follow_redirects=False)
        return SafeFetcher(client=client, resolver=public_resolver, sleep=lambda s: None)


@pytest.fixture
def web():
    return FakeWeb()


@pytest.fixture
def app(web):
    a = create_app("sqlite://", fetcher_factory=web.fetcher, scheduler=False)
    Base.metadata.create_all(a.state.engine)
    return a


@pytest.fixture
def client(app):
    with TestClient(app) as c:
        yield c


@pytest.fixture
def db(app):
    with app.state.session_factory() as s:
        yield s


RSS = """<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>Gov News</title>
<item><title>Prefeitura abre licitação para obras</title><link>https://gov.example/n/1?utm_source=x</link>
<description>A prefeitura anunciou licitação de R$ 2 milhões para obras públicas.</description>
<pubDate>Mon, 05 Jan 2026 10:00:00 GMT</pubDate><guid>g1</guid></item>
<item><title>Esporte do fim de semana</title><link>https://gov.example/n/2</link>
<description>Resultados dos jogos.</description><pubDate>data inválida</pubDate></item>
</channel></rss>"""

ARTICLE = """<html lang="pt-BR"><head><title>Licitação</title>
<meta property="article:published_time" content="2026-01-05T10:00:00-03:00">
<meta name="author" content="Assessoria"></head><body><article><h1>Licitação</h1>
<p>A prefeitura anunciou licitação de R$ 2 milhões para obras públicas. O edital foi publicado em 05/01/2026 e as propostas serão recebidas até o fim do mês.</p>
<p>Mais um parágrafo com conteúdo suficiente para a extração funcionar de forma adequada pela biblioteca.</p>
</article><script>alert(1)</script></body></html>"""
