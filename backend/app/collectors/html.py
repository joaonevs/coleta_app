import re
from urllib.parse import urljoin, urlsplit

import trafilatura
from bs4 import BeautifulSoup
from app.collectors.base import RawDocument
from app.collectors.normalize import normalize_text, normalize_url, parse_date
from app.collectors.safe_fetch import FetchError, FetchResult, SafeFetcher


_BLOCK_MARKERS = ("javascript is disabled", "enable javascript", "enable cookies", "captcha",
                  "just a moment", "verify you are human", "access denied", "client challenge",
                  "are you a robot", "checking your browser", "acesso negado", "ative o javascript")


def looks_like_block_page(text: str | None) -> bool:
    """Páginas de desafio/bloqueio (anti-bot, CAPTCHA) não são conteúdo. NÃO as contornamos."""
    if not text:
        return False
    t = text.lower()
    return len(t) < 1500 and any(m in t for m in _BLOCK_MARKERS)


_SKIP_EXT = (".pdf", ".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp", ".ico", ".zip", ".rar", ".7z",
             ".mp3", ".mp4", ".avi", ".mov", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
             ".csv", ".json", ".xml", ".css", ".js", ".exe")


_META_REFRESH = re.compile(r"url\s*=\s*['\"]?([^'\";\s]+)", re.I)
# navegação em JavaScript com URL literal (apenas LEITURA do texto; nenhum script é executado)
_JS_NAV = re.compile(r"""(?:location(?:\.href)?\s*=\s*|location\.(?:replace|assign)\(\s*)["']([^"'\s]+)["']""")
# URLs literais de páginas dentro de scripts (menus montados em JS); só com scan_scripts=True
_SCRIPT_URL = re.compile(r"""["']((?:https?://|/|\.\./|\./)?[\w\-./%]+\.(?:aspx?|html?|php|jsp)(?:\?[\w\-.%=&;/]*)?)["']""", re.I)


def _candidate_hrefs(soup: BeautifulSoup, scan_scripts: bool):
    for a in soup.find_all(["a", "area"], href=True):
        yield a["href"]
    for f in soup.find_all(["frame", "iframe"], src=True):
        yield f["src"]
    for m in soup.find_all("meta", attrs={"http-equiv": re.compile("^refresh$", re.I)}):
        mm = _META_REFRESH.search(m.get("content", "") or "")
        if mm:
            yield mm.group(1)
    for sc in soup.find_all("script"):
        code = sc.get_text() or ""
        for mm in _JS_NAV.finditer(code):
            yield mm.group(1)
        if scan_scripts:
            for mm in _SCRIPT_URL.finditer(code):
                yield mm.group(1)


def extract_links(soup: BeautifulSoup, base_url: str, scan_scripts: bool = False) -> list[str]:
    """Links http(s) da página: <a>, <area>, <frame>/<iframe>, meta refresh, redirecionamento em JS
    com URL literal e (opcional) URLs de páginas citadas em scripts. Absolutos, normalizados,
    sem duplicatas e sem arquivos binários."""
    seen, out = set(), []
    for href in _candidate_hrefs(soup, scan_scripts):
        href = (href or "").strip()
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        absu = urljoin(base_url, href)
        if urlsplit(absu).scheme not in ("http", "https"):
            continue
        if urlsplit(absu).path.lower().endswith(_SKIP_EXT):
            continue
        norm = normalize_url(absu)
        if norm not in seen:
            seen.add(norm)
            out.append(norm)
    return out


def _decode(content: bytes, content_type: str | None) -> str:
    enc = "utf-8"
    if content_type and "charset=" in content_type.lower():
        enc = content_type.lower().split("charset=")[1].split(";")[0].strip()
    try:
        return content.decode(enc)
    except (LookupError, UnicodeDecodeError):
        return content.decode("utf-8", errors="replace")


def parse_html(html: str, url: str, scan_scripts: bool = False) -> RawDocument:
    """Extrai título, texto e metadados. Nunca executa scripts; só lê o DOM estático."""
    soup = BeautifulSoup(html, "html.parser")
    links = extract_links(soup, url, scan_scripts)

    def meta(*names):
        for n in names:
            tag = soup.find("meta", attrs={"property": n}) or soup.find("meta", attrs={"name": n})
            if tag and tag.get("content"):
                return tag["content"].strip()
        return None

    title = meta("og:title") or (soup.title.string.strip() if soup.title and soup.title.string else None)
    text = trafilatura.extract(html, url=url, include_comments=False, include_tables=True)
    if not text:  # fallback simples
        for t in soup(["script", "style", "noscript"]):
            t.decompose()
        text = soup.get_text("\n")
    text = normalize_text(text)
    canonical = soup.find("link", rel="canonical")
    return RawDocument(
        url=(canonical["href"] if canonical and canonical.get("href", "").startswith("http") else url),
        title=title, text=text or None,
        author=meta("author", "article:author"),
        published_at=parse_date(meta("article:published_time", "date", "DC.date", "pubdate")),
        updated_at=parse_date(meta("article:modified_time", "last-modified")),
        language=(soup.html.get("lang") if soup.html else None),
        extraction_state="ok" if text else "vazio", links=links,
        meta={"origin": "html_page", "og_site_name": meta("og:site_name")})


class HtmlCollector:
    name = "html"

    def __init__(self, fetcher: SafeFetcher):
        self.fetcher = fetcher

    def fetch_one(self, url: str, etag=None, last_modified=None, allow_host=None,
                  scan_scripts: bool = False) -> tuple[RawDocument | None, FetchResult]:
        res = self.fetcher.fetch(url, etag=etag, last_modified=last_modified, allow_host=allow_host)
        if res.not_modified:
            return None, res
        ctype = (res.content_type or "").lower()
        if ctype and not any(t in ctype for t in ("html", "xml", "text/plain")):
            raise FetchError(f"Tipo de conteúdo não suportado nesta versão: {ctype}")
        doc = parse_html(_decode(res.content, res.content_type), res.url, scan_scripts)
        if looks_like_block_page(doc.text):
            raise FetchError("Página de desafio/bloqueio detectada (anti-bot/CAPTCHA); conteúdo descartado.")
        doc.etag, doc.last_modified = res.headers.get("etag"), res.headers.get("last-modified")
        return doc, res

    def collect(self, url: str, **kw) -> list[RawDocument]:
        doc, _ = self.fetch_one(url)
        return [doc] if doc else []
