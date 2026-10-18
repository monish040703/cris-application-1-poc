"""ASGI entry point: uvicorn app.main:app."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import sessionmaker

from app.config import Settings, load_settings
from app.db import build_engine
from app.health import router


def create_app(settings: Settings | None = None) -> FastAPI:
    """Validate settings and prepare a lazy engine; never connect or migrate at startup."""
    configured = settings if settings is not None else load_settings()
    engine = build_engine(configured)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        try:
            yield
        finally:
            engine.dispose()

    application = FastAPI(title="Cris Application 1 POC", lifespan=lifespan)
    application.state.session_factory = sessionmaker(bind=engine)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=configured.cors_origins,
        allow_credentials=False,
        allow_methods=["GET"],
        allow_headers=[],
    )
    application.include_router(router)
    return application


app = create_app()
