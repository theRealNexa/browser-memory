from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .config import ALLOWED_HOSTS
from .routers import accounts, projects, tabs
from .security import register_origin_guard

STATIC_DIR = Path(__file__).resolve().parent / "static"


def create_app() -> FastAPI:
    app = FastAPI(title="Browser Memory", version=__version__)

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)
    register_origin_guard(app)

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__}

    app.include_router(accounts.router)
    app.include_router(projects.router)
    app.include_router(tabs.router)

    @app.get("/accounts", include_in_schema=False)
    def accounts_page() -> FileResponse:
        return FileResponse(STATIC_DIR / "accounts.html")

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    return app


app = create_app()