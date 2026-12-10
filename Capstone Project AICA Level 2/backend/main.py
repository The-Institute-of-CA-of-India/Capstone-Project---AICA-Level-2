"""Starlette ASGI application entrypoint for Bharat TaxPlanner Full-Stack App."""

from contextlib import asynccontextmanager
from typing import AsyncIterator

from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from backend import config
from backend.database import init_db
from backend.routes_auth import auth_routes
from backend.routes_plans import plan_routes
from backend.routes_tax import tax_routes
from backend.seed import ensure_demo_seeded


@asynccontextmanager
async def lifespan(_app: Starlette) -> AsyncIterator[None]:
    """Initialize SQLite schema and seed demo workspace on startup."""
    init_db()
    ensure_demo_seeded()
    yield


async def health_handler(_request: Request) -> JSONResponse:
    return JSONResponse({"status": "ok", "service": "bharat-taxplanner"})


async def index_handler(_request: Request) -> FileResponse:
    return FileResponse(config.FRONTEND_DIR / "index.html")


async def favicon_handler(_request: Request) -> Response:
    svg = "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'><rect width='64' height='64' rx='14' fill='#3b82f6'/><text x='50%' y='54%' dominant-baseline='middle' text-anchor='middle' font-size='38' font-family='Arial' font-weight='bold' fill='white'>₹</text></svg>"
    return Response(content=svg, media_type="image/svg+xml")


async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)


def create_app() -> Starlette:
    config.FRONTEND_DIR.mkdir(parents=True, exist_ok=True)
    routes = [
        Route("/api/health", health_handler, methods=["GET"]),
        *auth_routes,
        *tax_routes,
        *plan_routes,
        Route("/", index_handler, methods=["GET"]),
        Route("/favicon.ico", favicon_handler, methods=["GET"]),
        Mount("/static", app=StaticFiles(directory=str(config.FRONTEND_DIR)), name="static"),
    ]
    return Starlette(
        debug=False,
        routes=routes,
        lifespan=lifespan,
        exception_handlers={HTTPException: http_exception_handler},
    )


app = create_app()
