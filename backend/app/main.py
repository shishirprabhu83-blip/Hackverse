from __future__ import annotations

from pathlib import Path
from typing import Dict

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers

settings = get_settings()

OPENAPI_TAGS = [
    {"name": "Health", "description": "Service health and readiness probes."},
    {"name": "Authentication", "description": "User registration, JWT login, refresh, and profile."},
    {"name": "Circuits", "description": "Digital circuit JSON validation and CRUD operations."},
    {
        "name": "Simulation & Verification",
        "description": "Boolean simulation, truth-table generation, automated verification, and formal equivalence checking.",
    },
    {
        "name": "ATPG & Fault Simulation",
        "description": "Test-vector generation/compaction and stuck-at/mutation/bridging fault coverage simulation.",
    },
    {
        "name": "Simplification, Timing & Analytics",
        "description": "SymPy Boolean simplification, logic-depth/critical-path timing, and analytics.",
    },
    {"name": "PDF Reports", "description": "ReportLab PDF verification report generation."},
    {
        "name": "AI Voice Agent",
        "description": "Customizable autonomous voice & text assistant with tool calling, memory, and audit logs.",
    },
    {
        "name": "AI Assistant",
        "description": "Validated direct chat interface backed by the configured LLM provider.",
    },
    {
        "name": "EEE Virtual Laboratory",
        "description": "Multi-domain SPICE MNA, AC/Transient, Power Electronics, Electrical Machines, Instrumentation & Learning Lab.",
    },
]


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description=(
            "100% software-based automated digital combinational circuit verification backend "
            "featuring Boolean simulation, truth-table synthesis, SymPy simplification & SAT "
            "equivalence checking, ATPG & vector compaction, stuck-at/mutation/bridging fault "
            "simulation, critical-path timing analysis, analytics, and ReportLab PDF reporting."
        ),
        openapi_tags=OPENAPI_TAGS,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition", "X-Report-Id"],
    )

    register_exception_handlers(app)
    app.include_router(api_router, prefix=settings.API_V1_PREFIX)

    @app.get("/health", tags=["Health"], summary="Health check")
    def health_check() -> Dict[str, str]:
        return {
            "status": "healthy",
            "service": settings.APP_NAME,
            "version": settings.APP_VERSION,
        }

    frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if frontend_dist.is_dir():
        app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")
    else:

        @app.get("/", include_in_schema=False)
        def root_redirect() -> RedirectResponse:
            return RedirectResponse(url="/docs")

    return app


app = create_app()
