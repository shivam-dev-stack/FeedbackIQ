import logging
import time
from uuid import uuid4

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.routes import (
    ai,
    analytics,
    billing,
    documents,
    feedback,
    governance,
    organizations,
    projects,
    users,
)
from app.api.routes.auth import router as auth_router
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, request_id_ctx

configure_logging(settings.LOG_LEVEL)
logger = logging.getLogger(__name__)

if settings.SENTRY_DSN:
    try:
        import sentry_sdk

        sentry_sdk.init(
            dsn=settings.SENTRY_DSN,
            environment=settings.ENVIRONMENT,
            traces_sample_rate=0.1,
        )
    except Exception:
        logger.warning("Failed to initialize Sentry SDK", exc_info=True)


app = FastAPI(
    title="FeedbackIQ API",
    version="0.6.0",
)

register_exception_handlers(app)


@app.middleware("http")
async def request_context_middleware(request: Request, call_next):
    incoming_id = request.headers.get("X-Request-ID", "").strip()
    req_id = incoming_id[:64] if incoming_id else uuid4().hex
    token = request_id_ctx.set(req_id)
    start = time.perf_counter()
    try:
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
        response.headers["X-Request-ID"] = req_id
        logger.info(
            "http_request",
            extra={
                "http_method": request.method,
                "http_path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            },
        )
        return response
    finally:
        request_id_ctx.reset(token)


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Content-Type",
        "Authorization",
        settings.CSRF_HEADER_NAME,
        "X-Organization-Id",
        "X-Request-ID",
    ],
)

app.include_router(auth_router)
app.include_router(users.router)
app.include_router(organizations.router)
app.include_router(projects.router)
app.include_router(documents.router)
app.include_router(feedback.router)
app.include_router(ai.router)
app.include_router(analytics.router)
app.include_router(governance.router)
app.include_router(billing.router)


@app.get("/health")
async def health_check():
    return {"status": "ok"}


@app.get("/health/ready")
@app.get("/health/db")
async def database_health_check():
    try:
        async with AsyncSessionLocal() as session:
            result = await session.execute(text("SELECT 1"))
            return {"status": "ready", "database": result.scalar()}
    except Exception:
        logger.exception("Database readiness check failed")
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "unavailable", "database": "unavailable"},
        )
