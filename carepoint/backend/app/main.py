from __future__ import annotations

import os
from datetime import datetime, timezone
from collections.abc import Callable

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import sessionmaker

from .config import Settings, load_settings
from . import audit as audit_log
from .db import Base, make_engine
from .routers import admin, appointments, auth, clinical, fhir
from .security import LoginThrottle
from .services.summarizer import AzureOpenAISummarizer, RuleSummarizer, Summarizer

CSP = "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'self'"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def default_summarizer() -> Summarizer:
    return AzureOpenAISummarizer() if os.getenv("AZURE_OPENAI_ENDPOINT") else RuleSummarizer()


def create_app(settings: Settings | None = None, now: Callable[[], datetime] | None = None,
               summarizer: Summarizer | None = None) -> FastAPI:
    settings = settings or load_settings()
    engine = make_engine(settings.database_url)
    Base.metadata.create_all(engine)  # fine for a demo; use Alembic migrations in production
    audit_log.ensure_head(engine)
    prod = settings.env == "prod"
    app = FastAPI(title="CarePoint API", docs_url=None if prod else "/api/docs", redoc_url=None,
                  openapi_url=None if prod else "/api/openapi.json")
    app.state.settings = settings
    app.state.session_factory = sessionmaker(engine, expire_on_commit=False)
    app.state.now = now or _utcnow
    app.state.summarizer = summarizer or default_summarizer()
    app.state.throttle = LoginThrottle(settings.max_failed_logins, settings.lockout_minutes)

    api = APIRouter(prefix="/api")

    @api.get("/health")
    def health():
        return {"status": "ok"}

    for r in (auth.router, clinical.router, appointments.router, admin.router, fhir.router):
        api.include_router(r)
    app.include_router(api)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        path = request.url.path
        if path.startswith("/api"):
            response.headers["Cache-Control"] = "no-store"  # responses can contain PHI
        if not path.startswith("/api/docs"):
            response.headers["Content-Security-Policy"] = CSP
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        # Drop the echoed "input": a rejected login body would otherwise reflect the password back.
        detail = [{"loc": e["loc"], "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
        return JSONResponse(status_code=422, content={"detail": detail})

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})  # no stack traces or PHI

    if settings.static_dir and os.path.isdir(settings.static_dir):
        app.mount("/", StaticFiles(directory=settings.static_dir, html=True), name="spa")
    return app
