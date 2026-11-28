from datetime import timezone
from app.collectors.normalize import content_hash, normalize_url, parse_date


def test_url_normalization():
    assert normalize_url("HTTPS://Gov.Example:443/a/b/?utm_source=x&b=2&a=1#frag") == "https://gov.example/a/b?a=1&b=2"
    assert normalize_url("http://x.com") == "http://x.com/"
    assert normalize_url("http://x.com:8080/p") == "http://x.com:8080/p"


def test_hash_ignores_whitespace_but_not_content():
    assert content_hash("a  b\n c") == content_hash("a b c")
    assert content_hash("a b c") != content_hash("a b d")


def test_dates_missing_invalid_and_timezones():
    assert parse_date(None) is None and parse_date("") is None
    assert parse_date("data inválida") is None
    assert parse_date("1850-01-01") is None  # implausível
    d = parse_date("2026-01-05T10:00:00-03:00")
    assert d.tzinfo is not None and d.astimezone(timezone.utc).hour == 13
    assert parse_date("2026-01-05").tzinfo is not None  # sem fuso => UTC
