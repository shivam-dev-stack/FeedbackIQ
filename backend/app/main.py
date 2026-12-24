import logging

from fastapi import Depends, FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.routes import projects
from app.api.routes.auth import router as auth_router
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.security import get_current_user

logger = logging.getLogger(__name__)


app = FastAPI(
    title="FeedbackIQ API",
    version="0.1.0",
)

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
    ],
)

app.include_router(auth_router)
app.include_router(projects.router)


@app.get("/me")
async def get_me(user=Depends(get_current_user)):
    return {
        "id": str(user.id),
        "email": user.email,
        "email_verified": bool(getattr(user, "email_confirmed_at", None)),
    }


@app.get("/health")
async def health_check():
    return {"status": "ok"}


@app.get("/health/db")
async def database_health_check():
    try:
        async with AsyncSessionLocal() as session:
            result = await session.execute(text("SELECT 1"))
            return {"database": result.scalar()}
    except Exception:
        logger.exception("Database health check failed")
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"database": "unavailable"},
        )