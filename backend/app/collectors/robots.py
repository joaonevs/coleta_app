"""Verificação de robots.txt para o rastreamento. Política conservadora:
- robots.txt inexistente (HTTP 4xx) => tudo permitido (padrão RFC 9309);
- erro de servidor/rede/bloqueio ao obter o robots.txt => nada é rastreado."""
from urllib.robotparser import RobotFileParser
from urllib.parse import urlsplit
from app.collectors.safe_fetch import FetchError, SafeFetcher, UnsafeURLError

AGENT = "InteligenciaPublicaBot"


class RobotsCache:
    def __init__(self, fetcher: SafeFetcher, agent: str = AGENT):
        self.fetcher, self.agent = fetcher, agent
        self._cache: dict[str, RobotFileParser | bool] = {}  # True = permite tudo, False = nega tudo

    def allowed(self, url: str) -> bool:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._cache:
            self._cache[origin] = self._load(origin)
        rules = self._cache[origin]
        if isinstance(rules, bool):
            return rules
        return rules.can_fetch(self.agent, url)

    def _load(self, origin: str):
        try:
            res = self.fetcher.fetch(f"{origin}/robots.txt")
        except UnsafeURLError:
            return False
        except FetchError as e:
            return str(e).startswith("HTTP 4")
        rp = RobotFileParser()
        rp.parse(res.content.decode("utf-8", errors="replace").splitlines())
        return rp
