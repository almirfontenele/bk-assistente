"""Agent routes – natural-language interface to the MainAgent."""

from __future__ import annotations

import logging
import os  # retained for FIRESTORE_EMULATOR_HOST check in get_capabilities
import threading
from functools import lru_cache
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from src.agents.main_agent import MainAgent
from src.auth import require_auth
from src.config.claude import MODEL

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/agent", tags=["agent"])

# ---------------------------------------------------------------------------
# Agent singleton – thread-safe, supports cache_clear() for tests
# ---------------------------------------------------------------------------

_agent_instance: Optional[MainAgent] = None
_agent_lock = threading.Lock()


def _get_agent() -> MainAgent:
    """Return a thread-safe cached :class:`MainAgent` instance.

    Unlike ``lru_cache``, this uses explicit double-checked locking so that
    concurrent startup requests in a multi-worker uvicorn cannot race, and the
    singleton can be cleared in tests via :func:`_clear_agent_cache` without
    touching ``lru_cache`` internals.

    Note: if model-related env vars change at runtime a process restart is
    required, as is standard for module-level configuration.  This is documented
    in the project README.
    """
    global _agent_instance
    if _agent_instance is not None:
        return _agent_instance
    with _agent_lock:
        if _agent_instance is None:
            _agent_instance = MainAgent()
    return _agent_instance  # type: ignore[return-value]


def _clear_agent_cache() -> None:
    """Reset the agent singleton (used in tests to clear state between runs)."""
    global _agent_instance
    with _agent_lock:
        _agent_instance = None


# Expose a cache_clear attribute so test code can call _get_agent.cache_clear()
# in the same way it did when _get_agent was decorated with lru_cache.
_get_agent.cache_clear = _clear_agent_cache  # type: ignore[attr-defined]


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------


class AgentQueryRequest(BaseModel):
    """Request body for the /query endpoint."""

    query: str = Field(
        ...,
        min_length=1,
        max_length=4096,
        description="Natural-language request directed at the agent.",
        examples=["Liste todos os usuários cadastrados."],
    )


class AgentQueryResponse(BaseModel):
    """Response body for the /query endpoint."""

    success: bool = Field(..., description="Whether the agent completed the task successfully.")
    response: str = Field(default="", description="Agent's natural-language response.")
    iterations: int = Field(default=0, description="Number of tool-delegation iterations used.")
    error: Optional[str] = Field(default=None, description="Error message if success is False.")
    truncated: bool = Field(
        default=False,
        description=(
            "True when the orchestration loop hit its iteration ceiling before the agent "
            "reached a natural stopping point.  The response may be incomplete."
        ),
    )


class CapabilityDetail(BaseModel):
    description: str
    operations: list[str]


class AgentCapabilitiesResponse(BaseModel):
    agents: dict[str, CapabilityDetail]
    environment: dict[str, str]


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post(
    "/query",
    response_model=AgentQueryResponse,
    status_code=status.HTTP_200_OK,
    summary="Send a natural-language query to the main agent",
)
async def query_agent(
    request: AgentQueryRequest,
    _identity: dict = Depends(require_auth),
) -> AgentQueryResponse:
    """Process a free-text request using the orchestrating :class:`~src.agents.main_agent.MainAgent`.

    The agent analyses the request, delegates to Firestore and/or Storage
    sub-agents as needed, and returns a consolidated natural-language response.
    """
    try:
        result = _get_agent().process_request(request.query)
    except Exception as exc:
        logger.exception("Unhandled error in /api/agent/query")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc

    return AgentQueryResponse(
        success=result.get("success", False),
        response=result.get("response", ""),
        iterations=result.get("iterations", 0),
        error=result.get("error"),
        truncated=result.get("truncated", False),
    )


@router.get(
    "/health",
    status_code=status.HTTP_200_OK,
    summary="Agent health-check",
)
async def agent_health() -> dict:
    """Return the operational status of the agent and its sub-agents."""
    return {
        "status": "ok",
        "model": MODEL,
        "subagents": {
            "firestore": "ready",
            "storage": "ready",
        },
    }


@router.get(
    "/capabilities",
    response_model=AgentCapabilitiesResponse,
    status_code=status.HTTP_200_OK,
    summary="List agent capabilities",
)
async def get_capabilities() -> AgentCapabilitiesResponse:
    """Describe what the agent and its sub-agents can do."""
    emulator_active = bool(os.getenv("FIRESTORE_EMULATOR_HOST"))
    return AgentCapabilitiesResponse(
        agents={
            "firestore": CapabilityDetail(
                description="Manages data in any Firestore collection.",
                operations=["query", "get", "create", "update", "delete", "list_collections"],
            ),
            "storage": CapabilityDetail(
                description="Manages files in Cloud Storage.",
                operations=["list", "metadata", "signed_url", "copy", "delete"],
            ),
        },
        environment={
            "mode": "local-emulator" if emulator_active else "cloud-gcp",
            "firestore_emulator": os.getenv("FIRESTORE_EMULATOR_HOST", "n/a"),
            "storage_emulator": os.getenv("GCLOUD_STORAGE_EMULATOR_HOST", "n/a"),
        },
    )
