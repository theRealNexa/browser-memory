from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .config import ALLOWED_HOSTS
from .routers import accounts, github, projects, tabs, templates
from .security import register_origin_guard
from .services.github import GitHubError

STATIC_DIR = Path(__file__).resolve().parent / "static"


def create_app() -> FastAPI:
    app = FastAPI(title="Browser Memory", version=__version__)

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)
    register_origin_guard(app)

    @app.exception_handler(GitHubError)
    async def github_error_handler(request: Request, exc: GitHubError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__}

    app.include_router(accounts.router)
    app.include_router(projects.router)
    app.include_router(github.router)
    app.include_router(templates.router)
    app.include_router(tabs.router)

    @app.get("/accounts", include_in_schema=False)
    def accounts_page() -> FileResponse:
        return FileResponse(STATIC_DIR / "accounts.html")

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    return app


app = create_app()