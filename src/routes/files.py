"""File management routes.

Provides direct REST endpoints for Cloud Storage operations, bypassing the
agent layer for deterministic, low-latency responses.

All mutating endpoints (upload, copy, delete) require a valid Bearer token
via the :func:`~src.auth.require_auth` dependency.
"""

from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import PurePosixPath
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, Field, field_validator

from src.auth import require_auth
from src.services.storage_service import StorageService

# Maximum accepted upload size (50 MB).  Requests exceeding this limit are
# rejected with HTTP 413 before any data is read into memory in full.
MAX_UPLOAD_BYTES: int = 50 * 1024 * 1024  # 50 MB

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/files", tags=["files"])


@lru_cache(maxsize=1)
def _get_service() -> StorageService:
    """Return a cached :class:`StorageService` instance (created once at startup)."""
    return StorageService()


def _sanitise_filename(raw: str) -> str:
    """Return a safe blob name derived from *raw*.

    Strips leading slashes and collapses any ``..`` path traversal components
    so that a caller cannot supply ``'../etc/passwd'`` or similar malicious
    paths as the target blob name.

    Parameters
    ----------
    raw:
        The filename string supplied by the client.

    Returns
    -------
    str
        A sanitised blob name consisting only of legitimate path components.

    Raises
    ------
    :class:`~fastapi.HTTPException` 400
        When the resulting name is empty after sanitisation.
    """
    # PurePosixPath resolves '..' components and strips leading '/'.
    parts = [p for p in PurePosixPath(raw).parts if p not in ("", "/", "..")]
    if not parts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid filename '{raw}': results in an empty path after sanitisation.",
        )
    return "/".join(parts)


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------


class FileMetadataResponse(BaseModel):
    name: str
    size: Optional[int] = None
    content_type: Optional[str] = None
    updated: Optional[str] = None
    public_url: Optional[str] = None


class FileListResponse(BaseModel):
    count: int
    files: List[FileMetadataResponse]


class SignedUrlResponse(BaseModel):
    filename: str
    url: str
    expires_in_hours: int


class CopyRequest(BaseModel):
    source: str = Field(..., description="Source blob path.")
    destination: str = Field(..., description="Destination blob path.")

    @field_validator("source", "destination", mode="before")
    @classmethod
    def _sanitise_path(cls, v: str) -> str:
        """Strip ``..`` traversal components from copy source/destination paths."""
        parts = [p for p in PurePosixPath(str(v)).parts if p not in ("", "/", "..")]
        if not parts:
            raise ValueError(
                f"Invalid blob path '{v}': results in an empty path after sanitisation."
            )
        return "/".join(parts)


class CopyResponse(BaseModel):
    source: str
    destination: str
    metadata: Dict[str, Any]


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get(
    "",
    response_model=FileListResponse,
    status_code=status.HTTP_200_OK,
    summary="List files",
)
async def list_files(
    prefix: str = Query(default="", description="Path prefix filter (e.g. 'uploads/')."),
    limit: int = Query(default=50, ge=1, le=500, description="Maximum number of results."),
    _identity: dict = Depends(require_auth),
) -> FileListResponse:
    """List blobs in the configured Cloud Storage bucket."""
    try:
        files = _get_service().list_files(prefix=prefix, limit=limit)
    except Exception as exc:
        logger.exception("Failed to list files")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc

    return FileListResponse(count=len(files), files=[FileMetadataResponse(**f) for f in files])


@router.get(
    "/{filename:path}/metadata",
    response_model=FileMetadataResponse,
    status_code=status.HTTP_200_OK,
    summary="Get file metadata",
)
async def get_file_metadata(
    filename: str,
    _identity: dict = Depends(require_auth),
) -> FileMetadataResponse:
    """Retrieve metadata for a specific file by its blob path."""
    try:
        metadata = _get_service().get_file_metadata(filename)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Failed to get metadata for %s", filename)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc

    return FileMetadataResponse(**metadata)


@router.get(
    "/{filename:path}/signed-url",
    response_model=SignedUrlResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate a signed download URL",
)
async def get_signed_url(
    filename: str,
    expiration_hours: int = Query(default=1, ge=1, le=168, description="URL validity in hours."),
    _identity: dict = Depends(require_auth),
) -> SignedUrlResponse:
    """Generate a time-limited signed URL for downloading a private file."""
    try:
        url = _get_service().get_signed_url(filename, expiration_hours)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Failed to generate signed URL for %s", filename)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc

    return SignedUrlResponse(filename=filename, url=url, expires_in_hours=expiration_hours)


@router.post(
    "/upload",
    response_model=FileMetadataResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a file",
)
async def upload_file(
    file: UploadFile = File(...),
    _identity: dict = Depends(require_auth),
) -> FileMetadataResponse:
    """Upload a file to Cloud Storage.

    The blob name is derived from the uploaded file's original filename.
    Leading slashes and ``..`` path traversal components are stripped to
    prevent path injection attacks.
    """
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File must have a filename.",
        )

    safe_name = _sanitise_filename(file.filename)

    # Reject oversized uploads before reading the entire body into memory.
    # ``file.size`` is populated by FastAPI/Starlette when Content-Length is
    # present; when absent we fall back to a streaming byte-count check.
    if file.size is not None and file.size > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=(
                f"File too large: {file.size} bytes received, "
                f"maximum allowed is {MAX_UPLOAD_BYTES} bytes ({MAX_UPLOAD_BYTES // (1024 * 1024)} MB)."
            ),
        )

    try:
        content = await file.read(MAX_UPLOAD_BYTES + 1)
        if len(content) > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=(
                    f"File too large: exceeds maximum allowed size of "
                    f"{MAX_UPLOAD_BYTES // (1024 * 1024)} MB."
                ),
            )
        metadata = _get_service().upload_file(
            filename=safe_name,
            content=content,
            content_type=file.content_type or "application/octet-stream",
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to upload file %s", safe_name)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc

    return FileMetadataResponse(**metadata)


@router.post(
    "/copy",
    response_model=CopyResponse,
    status_code=status.HTTP_200_OK,
    summary="Copy a file",
)
async def copy_file(
    body: CopyRequest,
    _identity: dict = Depends(require_auth),
) -> CopyResponse:
    """Copy a file from one path to another within the same bucket."""
    try:
        result = _get_service().copy_file(body.source, body.destination)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Failed to copy %s -> %s", body.source, body.destination)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc

    return CopyResponse(source=body.source, destination=body.destination, metadata=result)


@router.delete(
    "/{filename:path}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a file",
)
async def delete_file(
    filename: str,
    _identity: dict = Depends(require_auth),
) -> None:
    """Permanently delete a file from Cloud Storage."""
    try:
        _get_service().delete_file(filename)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Failed to delete file %s", filename)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc
