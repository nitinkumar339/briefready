"""FastAPI application entry point for BriefReady."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.analyze import router as analyze_router
from app.api.briefs import router as briefs_router
from app.core.config import settings

app = FastAPI(
    title="BriefReady API",
    description="Converts vague project requests into structured, evidence-based project briefs.",
    version="0.2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)

app.include_router(analyze_router)
app.include_router(briefs_router)
