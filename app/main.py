"""FastAPI application entrypoint:  uvicorn app.main:app"""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .api.routes import router
from .config import get_settings
from .services.jobs import JobManager

STATIC = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.settings = settings
    app.state.jobs = JobManager(settings)
    app.state.jobs.cleanup_expired()
    yield
    app.state.jobs.shutdown()


def create_app() -> FastAPI:
    app = FastAPI(
        title="IceSentinel",
        description="Lake ice break detection and monitoring from aerial video.",
        version=__version__,
        lifespan=lifespan,
    )
    app.include_router(router)
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC / "index.html")

    return app


app = create_app()
