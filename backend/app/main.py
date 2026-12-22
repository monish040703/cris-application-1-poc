"""ASGI entry point: uvicorn app.main:app."""

from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.audit import request_id_context
from app.auth.routes import router as auth_router
from app.auth.sessions import clear_cookie
from app.config import Settings, load_settings
from app.db import build_engine
from app.health import router
from app.rbac.routes import router as access_router
from app.workflow.routes import router as workflow_router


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
    application.state.settings = configured
    application.state.session_factory = sessionmaker(
        bind=engine, expire_on_commit=False, info={"cad_settings": configured}
    )

    @application.exception_handler(StarletteHTTPException)
    async def rejected(request: Request, error: StarletteHTTPException):
        response = JSONResponse(
            {"detail": error.detail}, status_code=error.status_code, headers=error.headers
        )
        if error.status_code == 401:
            clear_cookie(response)
        return response

    @application.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, error: RequestValidationError):
        # FastAPI's default includes raw input, including passwords/tokens.
        return JSONResponse({"detail": "Invalid request fields"}, status_code=422)

    @application.exception_handler(IntegrityError)
    async def conflict(request: Request, error: IntegrityError):
        return JSONResponse({"detail": "Record conflict; reload before retrying"}, status_code=409)

    @application.exception_handler(SQLAlchemyError)
    async def unavailable(request: Request, error: SQLAlchemyError):
        return JSONResponse({"detail": "Service unavailable"}, status_code=503)

    @application.middleware("http")
    async def private_responses(request: Request, call_next):
        request_id = uuid4()
        context = request_id_context.set(request_id)
        try:
            response = await call_next(request)
            if request.url.path.startswith("/api/v1/"):
                response.headers["Cache-Control"] = "no-store"
                response.headers["Referrer-Policy"] = "no-referrer"
                response.headers["X-Content-Type-Options"] = "nosniff"
                response.headers["X-Request-ID"] = str(request_id)
            return response
        finally:
            request_id_context.reset(context)

    application.add_middleware(
        CORSMiddleware,
        allow_origins=configured.cors_origins,
        allow_credentials=False,
        allow_methods=["GET"],
        allow_headers=[],
    )
    application.include_router(router)
    application.include_router(auth_router)
    application.include_router(access_router)
    application.include_router(workflow_router)
    return application


app = create_app()
