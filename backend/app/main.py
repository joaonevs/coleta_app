import asyncio
import logging
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from app.api.v1 import system
from app.api.v1.bridge import router as bridge_router
from app.api.v1.chat import router as chat_router
from app.api.v1.ipeadata import router as ipeadata_router
from app.api.v1.series import router as series_router
from app.api.v1.routes import router
from app.ai.llm import get_llm
from app.collectors.safe_fetch import SafeFetcher
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.core.security import read_guard
from app.db.session import make_engine, make_session_factory
from app.workers.scheduler import scheduler_loop

STATIC_DIR = Path(__file__).parent / "static"  # interface web compilada (frontend/ -> npm run build)
CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")


def create_app(database_url: str | None = None, fetcher_factory=None,
               scheduler: bool | None = None, llm_factory=None) -> FastAPI:
    s = get_settings()
    setup_logging(s.log_level)
    engine = make_engine(database_url or s.database_url)
    factory = make_session_factory(engine)
    use_scheduler = s.scheduler_enabled if scheduler is None else scheduler

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        task = None
        if use_scheduler:
            task = asyncio.create_task(scheduler_loop(factory, app.state.fetcher_factory,
                                                      s.scheduler_tick_seconds))
        yield
        if task:
            task.cancel()
        engine.dispose()

    app = FastAPI(title="Plataforma de Inteligência de Informações Públicas", version=system.VERSION,
                  lifespan=lifespan)
    app.state.engine, app.state.session_factory = engine, factory
    app.state.fetcher_factory = fetcher_factory or (lambda: SafeFetcher())
    app.state.llm_factory = llm_factory or (lambda: get_llm(get_settings()))
    guard = [Depends(read_guard)]
    app.include_router(system.public_router)
    app.include_router(system.auth_router)
    app.include_router(chat_router)
    for r in (router, ipeadata_router, series_router, bridge_router, system.router):
        app.include_router(r, dependencies=guard)

    @app.middleware("http")
    async def security_headers(request, call_next):
        resp = await call_next(request)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        if not request.url.path.startswith(("/docs", "/redoc", "/openapi")):  # o Swagger carrega scripts de CDN
            resp.headers.setdefault("Content-Security-Policy", CSP)
        return resp

    @app.get("/health", tags=["infra"])
    def health():
        try:
            with engine.connect() as c:
                c.execute(text("SELECT 1"))
            return {"status": "ok", "database": "ok"}
        except Exception as e:  # noqa: BLE001
            logging.getLogger(__name__).error("health: banco indisponível", extra={"ctx": {"error": str(e)[:200]}})
            from fastapi.responses import JSONResponse
            return JSONResponse({"status": "degradado", "database": "indisponivel"}, status_code=503)

    if (STATIC_DIR / "index.html").exists():
        app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="ui")  # por último: não esconde a API
    else:
        @app.get("/", include_in_schema=False)
        def root():
            return {"message": "API no ar. Interface web não construída (veja frontend/ e o README).",
                    "docs": "/docs"}

    return app


app = create_app()
