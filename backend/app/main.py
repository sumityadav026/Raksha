"""Main FastAPI application entry point for Raksha Privacy Shield."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.routes import router as api_router
from app.core.config import settings
from app.core.security import logger
from app.services.bert_ner import bert_pii_service


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Raksha Privacy Shield backend on %s:%s", settings.host, settings.port)
    bert_pii_service.load()
    yield
    logger.info("Shutting down Raksha Privacy Shield backend")


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_origin_regex=r"^chrome-extension://.*$" if settings.allow_extension_origins else None,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "X-Raksha-Token"],
)

app.include_router(api_router, prefix=settings.api_prefix)

_FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=str(_FRONTEND_DIST), html=True), name="frontend")
