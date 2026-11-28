import feedparser
from bs4 import BeautifulSoup
from app.collectors.base import RawDocument
from app.collectors.normalize import normalize_text, parse_date
from app.collectors.safe_fetch import SafeFetcher
from app.core.config import get_settings


def _plain(html: str | None) -> str:
    return normalize_text(BeautifulSoup(html or "", "html.parser").get_text(" ")) if html else ""


def parse_feed(content: bytes, limit: int | None = None) -> list[RawDocument]:
    parsed = feedparser.parse(content)
    if parsed.bozo and not parsed.entries:
        raise ValueError(f"Feed inválido: {parsed.bozo_exception}")
    docs = []
    for e in parsed.entries[: limit or get_settings().max_items_per_feed]:
        link = e.get("link")
        if not link:
            continue
        body = ""
        if e.get("content"):
            body = _plain(e["content"][0].get("value"))
        if not body:
            body = _plain(e.get("summary"))
        docs.append(RawDocument(
            url=link, title=normalize_text(e.get("title")) or None, text=body or None,
            author=e.get("author") or None,
            published_at=parse_date(e.get("published_parsed") or e.get("published")),
            updated_at=(None if e.get("updated_parsed") == e.get("published_parsed")  # fallback do feedparser
                        else parse_date(e.get("updated_parsed") or e.get("updated"))),
            original_id=e.get("id") or None, language=e.get("language") or parsed.feed.get("language"),
            extraction_state="ok" if body else "vazio",
            meta={"feed_title": parsed.feed.get("title"), "origin": "feed_entry"}))
    return docs


class RssCollector:
    name = "rss"

    def __init__(self, fetcher: SafeFetcher):
        self.fetcher = fetcher

    def collect(self, url: str, **kw) -> list[RawDocument]:
        res = self.fetcher.fetch(url)
        return parse_feed(res.content)
