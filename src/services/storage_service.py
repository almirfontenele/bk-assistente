"""Cloud Storage service.

:class:`StorageService` wraps the Google Cloud Storage client to provide
file listing, metadata retrieval, signed-URL generation, deletion and copying.
"""

from __future__ import annotations

import datetime
import logging
from typing import Any, Dict, List, Optional

from google.api_core.exceptions import NotFound
from google.cloud.storage import Bucket

from src.config.storage import get_storage_bucket

logger = logging.getLogger(__name__)


class StorageService:
    """High-level interface for Google Cloud Storage operations.

    Parameters
    ----------
    bucket:
        Optional pre-configured :class:`~google.cloud.storage.Bucket`.
        Inject a mock here in unit tests.
    """

    def __init__(self, bucket: Optional[Bucket] = None) -> None:
        self._bucket: Bucket = bucket or get_storage_bucket()

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    def list_files(self, prefix: str = "", limit: int = 50) -> List[Dict[str, Any]]:
        """List blobs in the bucket, optionally filtered by *prefix*.

        Parameters
        ----------
        prefix:
            Path prefix to filter results (e.g. ``"uploads/"``).
            An empty string lists all blobs (equivalent to no prefix filter).
        limit:
            Maximum number of results.

        Returns
        -------
        list[dict]
            Each entry contains ``name``, ``size``, ``content_type``,
            ``updated``, and ``public_url`` keys.
        """
        # Pass prefix='' (not None) consistently; GCS treats them the same but
        # an explicit empty string avoids any SDK-version ambiguity.
        blobs = self._bucket.list_blobs(prefix=prefix or "", max_results=limit)
        files: List[Dict[str, Any]] = []
        for blob in blobs:
            files.append(self._blob_to_dict(blob))
        return files

    def get_file_metadata(self, filename: str) -> Dict[str, Any]:
        """Retrieve metadata for a specific blob.

        Parameters
        ----------
        filename:
            Blob name (path within the bucket).

        Returns
        -------
        dict
            Blob metadata dictionary.

        Raises
        ------
        FileNotFoundError
            When the blob does not exist.  ``google.api_core.exceptions.NotFound``
            is caught and re-raised as :class:`FileNotFoundError` so that callers
            and route handlers can use the standard exception type.
        """
        blob = self._bucket.blob(filename)
        try:
            blob.reload()
        except NotFound:
            raise FileNotFoundError(f"File '{filename}' not found in bucket.")
        return self._blob_to_dict(blob)

    def get_signed_url(self, filename: str, expiration_hours: int = 1) -> str:
        """Generate a signed download URL for *filename*.

        The URL is valid for *expiration_hours* hours.

        Parameters
        ----------
        filename:
            Blob name.
        expiration_hours:
            Number of hours until the URL expires (1–168).

        Returns
        -------
        str
            Signed URL string.

        Raises
        ------
        ValueError
            When *expiration_hours* is outside the allowed range.
        FileNotFoundError
            When the blob does not exist.
        """
        if not 1 <= expiration_hours <= 168:
            raise ValueError("expiration_hours must be between 1 and 168.")

        blob = self._bucket.blob(filename)
        expiration = datetime.timedelta(hours=expiration_hours)
        try:
            url: str = blob.generate_signed_url(
                expiration=expiration,
                method="GET",
                version="v4",
            )
        except NotFound:
            raise FileNotFoundError(f"File '{filename}' not found in bucket.")
        logger.info("Generated signed URL for %s (expires in %dh)", filename, expiration_hours)
        return url

    # ------------------------------------------------------------------
    # Write / Mutate
    # ------------------------------------------------------------------

    def upload_file(
        self,
        filename: str,
        content: bytes,
        content_type: str = "application/octet-stream",
    ) -> Dict[str, Any]:
        """Upload raw bytes to *filename* in the bucket.

        Parameters
        ----------
        filename:
            Destination blob name.  Must be a sanitised value (path components
            such as ``..`` must be stripped by the caller before passing here).
        content:
            File contents as bytes.
        content_type:
            MIME type of the content.

        Returns
        -------
        dict
            Metadata of the uploaded blob.
        """
        blob = self._bucket.blob(filename)
        blob.upload_from_string(content, content_type=content_type)
        try:
            blob.reload()
        except NotFound:
            raise FileNotFoundError(f"Uploaded blob '{filename}' could not be retrieved after upload.")
        logger.info("Uploaded %d bytes to %s", len(content), filename)
        return self._blob_to_dict(blob)

    def delete_file(self, filename: str) -> None:
        """Delete a blob from the bucket.

        Parameters
        ----------
        filename:
            Blob name to delete.

        Raises
        ------
        FileNotFoundError
            When the blob does not exist.

        Notes
        -----
        The previous implementation called ``blob.exists()`` before
        ``blob.delete()``, creating a TOCTOU window: a concurrent delete between
        those two calls caused the SDK to raise a silent ``NotFound`` instead of
        ``FileNotFoundError``.  We now call ``blob.delete()`` directly and catch
        ``google.api_core.exceptions.NotFound``.
        """
        blob = self._bucket.blob(filename)
        try:
            blob.delete()
        except NotFound:
            raise FileNotFoundError(f"File '{filename}' not found in bucket.")
        logger.info("Deleted file %s", filename)

    def copy_file(self, source: str, destination: str) -> Dict[str, Any]:
        """Copy a blob within the same bucket.

        Parameters
        ----------
        source:
            Source blob name.
        destination:
            Destination blob name.

        Returns
        -------
        dict
            Metadata of the newly created destination blob.

        Raises
        ------
        FileNotFoundError
            When the source blob does not exist.
        """
        source_blob = self._bucket.blob(source)
        try:
            dest_blob = self._bucket.copy_blob(source_blob, self._bucket, destination)
        except NotFound:
            raise FileNotFoundError(f"Source file '{source}' not found in bucket.")
        dest_blob.reload()
        logger.info("Copied %s -> %s", source, destination)
        return self._blob_to_dict(dest_blob)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _blob_to_dict(blob: Any) -> Dict[str, Any]:
        """Serialise a :class:`~google.cloud.storage.Blob` to a plain dict."""
        return {
            "name": blob.name,
            "size": blob.size,
            "content_type": blob.content_type,
            "updated": blob.updated.isoformat() if blob.updated else None,
            "public_url": blob.public_url,
        }


__all__ = ["StorageService"]
