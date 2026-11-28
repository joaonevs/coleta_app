import hashlib
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from dateutil import parser as dtparser

_TRACKING = re.compile(r"^(utm_.*|fbclid|gclid|mc_cid|mc_eid|igshid|ref)$", re.I)


def fold(text: str) -> str:
    """Minúsculas e sem acentos, para comparar textos em português."""
    t = unicodedata.normalize("NFKD", (text or "").casefold())
    return "".join(c for c in t if not unicodedata.combining(c))


def normalize_url(url: str) -> str:
    """URL canônica: esquema/host minúsculos, sem fragmento, sem porta padrão,
    sem parâmetros de rastreamento, query ordenada."""
    parts = urlsplit(url.strip())
    scheme = parts.scheme.lower()
    host = (parts.hostname or "").lower().rstrip(".")
    port = parts.port
    if port and not ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
        host = f"{host}:{port}"
    query = sorted((k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
                   if not _TRACKING.match(k))
    path = parts.path or "/"
    if len(path) > 1:
        path = path.rstrip("/")
    return urlunsplit((scheme, host, path, urlencode(query), ""))


def domain_of(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def normalize_text(text: str | None) -> str:
    if not text:
        return ""
    text = unicodedata.normalize("NFC", text).replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def content_hash(text: str | None) -> str:
    """Hash do texto normalizado (case-sensitive; espaços normalizados)."""
    norm = re.sub(r"\s+", " ", normalize_text(text))
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


def parse_date(value) -> datetime | None:
    """Interpreta datas; retorna None se ausente/inválida (nunca inventa).
    Datas sem fuso são tratadas como UTC e isso fica a cargo do chamador registrar."""
    if value is None or value == "":
        return None
    try:
        if isinstance(value, datetime):
            dt = value
        elif isinstance(value, (tuple, list)) and len(value) >= 6:  # struct_time do feedparser
            dt = datetime(*value[:6])
        else:
            dt = dtparser.parse(str(value))
    except (ValueError, OverflowError, TypeError):
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    dt = dt.astimezone(timezone.utc)
    if dt.year < 1990 or dt > datetime.now(timezone.utc) + timedelta(days=366):
        return None  # fora de faixa plausível
    return dt
