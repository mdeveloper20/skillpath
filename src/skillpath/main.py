from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlmodel import SQLModel, create_engine

from skillpath import api, web
from skillpath.config import Settings, get_settings
from skillpath.skills import SkillGraph

STATIC_DIR = Path(__file__).parent / "static"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_engine(settings.database_url, connect_args={"check_same_thread": False})
        SQLModel.metadata.create_all(engine)
        app.state.engine = engine
        app.state.skills = SkillGraph.from_file(settings.skills_file)
        yield
        engine.dispose()

    app = FastAPI(title="skillpath", lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    app.include_router(api.router, prefix="/api")
    app.include_router(web.router)
    return app


app = create_app()
