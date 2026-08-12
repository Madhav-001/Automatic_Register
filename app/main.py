"""FastAPI application factory."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.api.auth import router as auth_router
from app.api.checkin import router as checkin_router
from app.api.import_data import router as import_router
from app.api.stats import router as stats_router
from app.api.admin import router as admin_router
from app.config import get_settings
from app.database import init_db
from app.logging_config import setup_logging

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging(debug=settings.debug)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        init_db()
        logger.info("Database initialized at %s", settings.database_path)
        yield

    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/api/docs" if settings.debug else None,
        redoc_url=None,
    )

    # CORS — allow all origins on local network (devices on same LAN)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Register API routers
    app.include_router(auth_router)
    app.include_router(checkin_router)
    app.include_router(import_router)
    app.include_router(stats_router)
    app.include_router(admin_router)

    # Serve static files
    static_dir = Path(__file__).parent / "static"
    static_dir.mkdir(exist_ok=True)
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    # Serve frontend pages
    templates_dir = Path(__file__).parent / "templates"

    @app.get("/", response_class=HTMLResponse)
    def index():
        return FileResponse(str(templates_dir / "index.html"))

    @app.get("/checkin", response_class=HTMLResponse)
    def checkin_page():
        return FileResponse(str(templates_dir / "checkin.html"))

    @app.get("/admin", response_class=HTMLResponse)
    def admin_page():
        return FileResponse(str(templates_dir / "admin.html"))

    @app.get("/setup", response_class=HTMLResponse)
    def setup_page():
        return FileResponse(str(templates_dir / "setup.html"))

    @app.get("/login", response_class=HTMLResponse)
    def login_page():
        return FileResponse(str(templates_dir / "login.html"))

    return app


app = create_app()
