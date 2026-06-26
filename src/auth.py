"""Authentication and authorisation helpers.

Implements Bearer-token validation via the ``BEARER_TOKEN`` environment
variable (for simple shared-secret scenarios) or Firebase ID-token verification
when ``FIREBASE_AUTH_ENABLED=true`` is set.

In local development (``AUTH_DISABLED=true``) the guard is bypassed entirely
so that emulator-based workflows are unaffected.

Architecture reference: architecture.md §6.2 – OAuth 2.0 / OIDC + RBAC.
"""

from __future__ import annotations

import hmac
import logging
import os

from fastapi import Depends, HTTPException, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

logger = logging.getLogger(__name__)

_bearer_scheme = HTTPBearer(auto_error=False)

# ---------------------------------------------------------------------------
# Configuration flags (read once at module load)
# ---------------------------------------------------------------------------

# NOTE: these are read dynamically inside require_auth() so that test code can
# toggle them via os.environ without a module re-import.
def _auth_disabled() -> bool:
    return os.getenv("AUTH_DISABLED", "false").lower() == "true"

def _firebase_auth_enabled() -> bool:
    return os.getenv("FIREBASE_AUTH_ENABLED", "false").lower() == "true"

def _static_bearer_token() -> str | None:
    return os.getenv("BEARER_TOKEN")


# ---------------------------------------------------------------------------
# Dependency
# ---------------------------------------------------------------------------


async def require_auth(
    credentials: HTTPAuthorizationCredentials | None = Security(_bearer_scheme),
) -> dict:
    """FastAPI dependency that enforces authentication on every call.

    Returns a minimal identity dict ``{"uid": str, "token": str}`` when the
    request is authorised, or raises :class:`~fastapi.HTTPException` 401/403.

    When ``AUTH_DISABLED=true`` (local development) the check is skipped and
    ``{"uid": "anonymous", "token": ""}`` is returned.
    """
    if _auth_disabled():
        logger.debug("Auth is disabled (AUTH_DISABLED=true) – skipping token check.")
        return {"uid": "anonymous", "token": ""}

    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials

    if _firebase_auth_enabled():
        return _verify_firebase_token(token)

    return _verify_static_token(token)


def _verify_static_token(token: str) -> dict:
    """Validate against the ``BEARER_TOKEN`` environment variable."""
    if not _static_bearer_token():
        logger.error(
            "BEARER_TOKEN env var is not set but AUTH_DISABLED is false and "
            "FIREBASE_AUTH_ENABLED is false.  All requests will be rejected."
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Server authentication is misconfigured.",
        )

    expected = _static_bearer_token()
    if not hmac.compare_digest(token, expected):  # type: ignore[arg-type]
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or expired token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return {"uid": "static", "token": token}


def _verify_firebase_token(token: str) -> dict:
    """Validate a Firebase ID token using the Admin SDK.

    Only the specific Firebase auth exception types (plus ``ValueError`` for
    malformed tokens) are caught and converted to 401 responses.  Any
    unexpected exception (``AttributeError``, ``TypeError``, etc.) is allowed
    to propagate so it surfaces as a 500 in logs rather than being silently
    swallowed as a 401, which would make production bugs very hard to diagnose.
    """
    import firebase_admin.auth as fb_auth  # noqa: PLC0415

    try:
        decoded = fb_auth.verify_id_token(token)
        return {"uid": decoded["uid"], "token": token}
    except (
        ValueError,
        fb_auth.InvalidIdTokenError,  # type: ignore[attr-defined]
        fb_auth.ExpiredIdTokenError,  # type: ignore[attr-defined]
        fb_auth.RevokedIdTokenError,  # type: ignore[attr-defined]
        fb_auth.CertificateFetchError,  # type: ignore[attr-defined]
    ) as exc:
        logger.warning("Firebase token verification failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Firebase token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


__all__ = ["require_auth"]
