"""FastAPI application entry point.

Initialises CORS, registers all routers and exposes a top-level health check.
CORS origins are configured via the ``CORS_ORIGINS`` environment variable
(comma-separated list of allowed origins).
"""

from __future__ import annotations

import logging
import os

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi

# Ensure .env files are loaded before anything else reads os.getenv.
import src.config  # noqa: F401 – side-effect: dotenv loaded

from src.routes import agent as agent_router
from src.routes import files as files_router
from src.routes import users as users_router

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s [%(levelname)s] %(name)s – %(message)s",
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Application
# ---------------------------------------------------------------------------

app = FastAPI(
    title="bk-assistente API",
    description=(
        "AI-powered assistant backed by Gemini, Firestore and Cloud Storage. "
        "Supports local emulators and GCP production environments.\n\n"
        "**Authentication**: All write endpoints require a `Bearer` token in the "
        "`Authorization` header.  Set `AUTH_DISABLED=true` (local dev only) to "
        "bypass the check, or configure `BEARER_TOKEN` / `FIREBASE_AUTH_ENABLED`."
    ),
    version="1.0.0",
)

# ---------------------------------------------------------------------------
# CORS – configured via environment variable, never hardcoded
# ---------------------------------------------------------------------------

_raw_origins = os.getenv("CORS_ORIGINS", "http://localhost:3000")
_allow_origins: list[str] = [o.strip() for o in _raw_origins.split(",") if o.strip()]
logger.info("CORS allow_origins: %s", _allow_origins)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allow_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Routers
# ---------------------------------------------------------------------------

app.include_router(agent_router.router)
app.include_router(users_router.router)
app.include_router(files_router.router)

# ---------------------------------------------------------------------------
# Root health check
# ---------------------------------------------------------------------------


@app.get("/health", tags=["health"], summary="Application health check")
async def health() -> dict:
    """Return application status and current environment mode."""
    return {
        "status": "ok",
        "environment": "local" if os.getenv("FIRESTORE_EMULATOR_HOST") else "cloud",
        "project": os.getenv("GOOGLE_CLOUD_PROJECT", "unknown"),
    }


# ---------------------------------------------------------------------------
# Dev server entry point
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# OpenAPI security scheme – declare Bearer so docs UI shows the lock icon
# ---------------------------------------------------------------------------


def _custom_openapi() -> dict:
    if app.openapi_schema:
        return app.openapi_schema
    schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
    )
    schema.setdefault("components", {}).setdefault("securitySchemes", {})["BearerAuth"] = {
        "type": "http",
        "scheme": "bearer",
        "bearerFormat": "JWT",
        "description": (
            "Use the static ``BEARER_TOKEN`` env var value, or a Firebase ID token "
            "when ``FIREBASE_AUTH_ENABLED=true``."
        ),
    }
    # Apply the scheme globally; individual public endpoints override with security: []
    schema["security"] = [{"BearerAuth": []}]
    app.openapi_schema = schema
    return app.openapi_schema


app.openapi = _custom_openapi  # type: ignore[method-assign]


if __name__ == "__main__":
    host = os.getenv("APP_HOST", "0.0.0.0")
    port = int(os.getenv("APP_PORT", "3000"))
    debug = os.getenv("APP_DEBUG", "false").lower() == "true"

    logger.info("Starting bk-assistente on %s:%d (debug=%s)", host, port, debug)
    uvicorn.run(
        "src.main:app",
        host=host,
        port=port,
        reload=debug,
        log_level=os.getenv("LOG_LEVEL", "info").lower(),
    )
