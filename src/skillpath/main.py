from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from skillpath import api, web
from skillpath.config import Settings, get_settings
from skillpath.curriculum import Curriculum
from skillpath.db import create_db_engine
from skillpath.llm import LLM
from skillpath.skills import SkillGraph

STATIC_DIR = Path(__file__).parent / "static"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_db_engine(settings.database_url)
        app.state.engine = engine
        app.state.skills = SkillGraph.from_file(settings.skills_file)
        app.state.curriculum = Curriculum.from_file(app.state.skills, settings.curriculum_file)
        app.state.llm = LLM(
            api_key=settings.openai_api_key,
            model=settings.llm_model,
            timeout=settings.llm_timeout,
            fault=settings.llm_fault,
        )
        yield
        engine.dispose()

    app = FastAPI(title="skillpath", lifespan=lifespan)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
        # The default handler echoes the input back, and a NaN in it cannot be sent as JSON.
        detail = [{key: item[key] for key in ("type", "loc", "msg")} for item in error.errors()]
        return JSONResponse({"detail": detail}, status.HTTP_422_UNPROCESSABLE_CONTENT)

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    app.include_router(api.router, prefix="/api")
    app.include_router(web.router)
    return app


app = create_app()
