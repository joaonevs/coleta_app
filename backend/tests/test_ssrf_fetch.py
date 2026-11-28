import httpx
import pytest
from app.collectors.safe_fetch import FetchError, UnsafeURLError, validate_url
from tests.conftest import public_resolver


@pytest.mark.parametrize("url", [
    "http://127.0.0.1/", "http://localhost.test/", "http://10.0.0.5/", "http://192.168.1.1/",
    "http://169.254.169.254/latest/meta-data/", "http://metadata.test/", "http://internal.test/",
    "http://[::1]/", "http://0.0.0.0/", "http://100.64.0.1/", "http://[::ffff:127.0.0.1]/",
    "file:///etc/passwd", "ftp://x.com/", "http://user:pw@ok.example/", "http:///nohost"])
def test_blocked_urls(url):
    with pytest.raises(UnsafeURLError):
        validate_url(url, public_resolver)


def test_public_url_allowed():
    assert validate_url("https://gov.example/x", public_resolver)


def test_redirect_to_private_is_blocked(web):
    web.add("https://gov.example/r", status=302, headers={"location": "http://internal.test/admin"})
    with pytest.raises(UnsafeURLError):
        web.fetcher().fetch("https://gov.example/r")
    assert not any("internal.test" in c for c in web.calls)  # nem chegou a requisitar


def test_redirect_to_public_followed_and_limit(web):
    web.add("https://gov.example/a", status=301, headers={"location": "/b"})
    web.add("https://gov.example/b", "ok")
    assert web.fetcher().fetch("https://gov.example/a").content == b"ok"
    web.add("https://gov.example/loop", status=302, headers={"location": "/loop"})
    with pytest.raises(FetchError):
        web.fetcher().fetch("https://gov.example/loop")


def test_size_limit(web, monkeypatch):
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "http_max_bytes", 100)
    web.add("https://gov.example/big", b"x" * 1000)
    with pytest.raises(FetchError, match="excede"):
        web.fetcher().fetch("https://gov.example/big")


def test_unexpected_http_and_network_errors(web):
    web.add("https://gov.example/404", status=404)
    with pytest.raises(FetchError):
        web.fetcher().fetch("https://gov.example/404")
    web.add("https://gov.example/500", status=500)
    with pytest.raises(FetchError, match="tentativas"):
        web.fetcher().fetch("https://gov.example/500")
    assert web.calls.count("https://gov.example/500") == 3  # 1 + 2 retentativas
    web.fail("https://gov.example/down", httpx.ConnectError("recusada"))
    with pytest.raises(FetchError):
        web.fetcher().fetch("https://gov.example/down")


def test_dns_failure(web):
    import socket
    def bad(host, port): raise socket.gaierror("nx")
    f = web.fetcher(); f.resolver = bad
    with pytest.raises(FetchError, match="DNS"):
        f.fetch("https://nao-existe.example/")


def test_conditional_get_304(web):
    web.add("https://gov.example/c", status=304)
    assert web.fetcher().fetch("https://gov.example/c", etag='"x"').not_modified
