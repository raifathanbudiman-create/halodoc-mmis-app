"""Starlette ASGI Application entrypoint for Halodoc MMIS Full-Stack (Local & Vercel Serverless)."""
from __future__ import annotations

import threading
from contextlib import asynccontextmanager

from sqlalchemy.exc import IntegrityError
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from backend.config import APP_DEBUG, AUTO_SEED_DEMO_DATA, FRONTEND_DIR
from backend.database import get_db, init_db
from backend.routes import (
    admin,
    analytics,
    articles,
    auth,
    doctors,
    hilda,
    homecare,
    pharmacy,
    predictions,
    profile,
    rme,
)
from backend.seed import seed_database

_init_lock = threading.Lock()
_initialized_for_url: str | None = None


def ensure_initialized() -> None:
    """Idempotent DB schema init & demo seed (guarantees readiness on Vercel cold starts)."""
    global _initialized_for_url
    from backend.database import engine

    curr_url = str(engine.url)
    if _initialized_for_url == curr_url:
        return
    with _init_lock:
        if _initialized_for_url == curr_url:
            return
        init_db()
        if AUTO_SEED_DEMO_DATA:
            with get_db() as db:
                try:
                    seed_database(db)
                except IntegrityError:
                    # Another concurrent serverless instance seeded the database first
                    db.rollback()
        _initialized_for_url = curr_url


@asynccontextmanager
async def lifespan(_app: Starlette):
    ensure_initialized()
    yield


async def health_check(_request: Request) -> JSONResponse:
    from backend.database import engine

    return JSONResponse(
        {
            "status": "ok",
            "service": "halodoc-mmis-fullstack",
            "database": engine.dialect.name,
        }
    )


async def serve_spa_index(_request: Request):
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        return JSONResponse({"error": "Frontend index.html belum tersedia."}, status_code=500)
    return FileResponse(index_path)


async def unhandled_error(_request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        {"error": "Terjadi kesalahan internal pada server.", "detail": str(exc) if APP_DEBUG else None},
        status_code=500,
    )


class NoCacheStaticMiddleware(BaseHTTPMiddleware):
    """Ensure DB is initialized on serverless cold starts & prevent stale ES module caching."""

    async def dispatch(self, request: Request, call_next):
        ensure_initialized()
        response = await call_next(request)
        path = request.url.path
        if path == "/" or path.startswith("/src/") or not path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
        return response


def create_app() -> Starlette:
    api_routes = [
        Route("/api/health", health_check, methods=["GET"]),
        *auth.routes,
        *profile.routes,
        *doctors.routes,
        *pharmacy.routes,
        *homecare.routes,
        *rme.routes,
        *articles.routes,
        *admin.routes,
        *hilda.routes,
        *predictions.routes,
        *analytics.routes,
    ]

    static_routes = []
    if (FRONTEND_DIR / "src").exists():
        static_routes.append(Mount("/src", app=StaticFiles(directory=str(FRONTEND_DIR / "src")), name="src"))
    static_routes.append(Route("/", serve_spa_index, methods=["GET"]))
    static_routes.append(Route("/{path:path}", serve_spa_index, methods=["GET"]))

    return Starlette(
        debug=APP_DEBUG,
        routes=[*api_routes, *static_routes],
        middleware=[Middleware(NoCacheStaticMiddleware)],
        lifespan=lifespan,
        exception_handlers={500: unhandled_error},
    )


app = create_app()
