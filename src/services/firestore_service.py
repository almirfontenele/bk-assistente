"""Generic Firestore service.

:class:`FirestoreService` provides CRUD and query operations against *any*
Firestore collection.  It is intentionally collection-agnostic so that new
data models can be added without touching this module.

Usage::

    svc = FirestoreService()
    svc.create_document("users", "uid-123", {"name": "Alice", "email": "alice@example.com"})
    doc = svc.get_document("users", "uid-123")
    results = svc.query_documents("users", field="name", operator="==", value="Alice")
"""

from __future__ import annotations

import logging
import re
import uuid
from typing import Any, Dict, List, Optional

from google.cloud.firestore import Client
from google.cloud.firestore_v1.base_query import FieldFilter

from src.config.firestore import get_firestore_client

logger = logging.getLogger(__name__)

# Operators accepted by Firestore's where() filter.
VALID_OPERATORS = frozenset(["==", "<", ">", "<=", ">=", "!=", "in", "not-in", "array-contains"])

# Allowlist for Firestore collection/document ID characters.
# Firestore rejects IDs that contain '/', '.', or are purely '..' / '.'.
_COLLECTION_NAME_RE = re.compile(r'^[A-Za-z0-9_\-]{1,1500}$')


def _validate_collection(collection: str) -> None:
    """Raise :class:`ValueError` when *collection* contains unsafe characters.

    Firestore collection names must not contain forward-slashes or other path
    separators that could be abused to reach unexpected resources.  This
    validates the name before it reaches the SDK so callers receive a clear
    error message rather than an opaque Google API exception.

    Parameters
    ----------
    collection:
        Collection name to validate.

    Raises
    ------
    ValueError
        When the name contains disallowed characters or path components.
    """
    if not collection or not _COLLECTION_NAME_RE.match(collection):
        raise ValueError(
            f"Invalid collection name '{collection}'. "
            "Collection names must consist of letters, digits, underscores or "
            "hyphens only (no slashes, dots, or other path characters)."
        )


class FirestoreService:
    """Generic Firestore CRUD & query service.

    Parameters
    ----------
    client:
        Optional pre-built Firestore client.  Primarily used in tests to inject
        a mock.  When *None* the module-level :func:`get_firestore_client`
        factory is called.
    """

    def __init__(self, client: Optional[Client] = None) -> None:
        self._db: Client = client or get_firestore_client()

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    def get_document(self, collection: str, document_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve a single document by its ID.

        Parameters
        ----------
        collection:
            Firestore collection name (e.g. ``"users"``).
        document_id:
            Document identifier.

        Returns
        -------
        dict or None
            Document data with the ``id`` field injected, or *None* when the
            document does not exist.

        Raises
        ------
        ValueError
            When *collection* contains disallowed characters.
        """
        _validate_collection(collection)
        doc_ref = self._db.collection(collection).document(document_id)
        snapshot = doc_ref.get()
        if not snapshot.exists:
            logger.debug("Document %s/%s not found", collection, document_id)
            return None
        data = snapshot.to_dict() or {}
        data["id"] = document_id
        return data

    def list_documents(
        self,
        collection: str,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        """Return up to *limit* documents from *collection*.

        Parameters
        ----------
        collection:
            Firestore collection name.
        limit:
            Maximum number of documents to return (default 20).

        Raises
        ------
        ValueError
            When *collection* contains disallowed characters.
        """
        _validate_collection(collection)
        docs = self._db.collection(collection).limit(limit).stream()
        result: List[Dict[str, Any]] = []
        for doc in docs:
            data = doc.to_dict() or {}
            data["id"] = doc.id
            result.append(data)
        return result

    def query_documents(
        self,
        collection: str,
        field: Optional[str] = None,
        operator: str = "==",
        value: Any = None,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        """Query documents with an optional equality/comparison filter.

        When *field* or *value* is *None*, falls back to :meth:`list_documents`.

        Parameters
        ----------
        collection:
            Firestore collection name.
        field:
            Document field name to filter on.
        operator:
            Comparison operator string (``"=="``, ``"<"``, etc.).
        value:
            Value to compare against.
        limit:
            Maximum number of results.

        Returns
        -------
        list[dict]
            Matching documents, each with an ``id`` field injected.

        Raises
        ------
        ValueError
            When *operator* is not in the allowed set or *collection* is invalid.
        """
        _validate_collection(collection)

        if field is None or value is None:
            return self.list_documents(collection, limit=limit)

        if operator not in VALID_OPERATORS:
            raise ValueError(
                f"Invalid operator '{operator}'. Allowed: {sorted(VALID_OPERATORS)}"
            )

        query = (
            self._db.collection(collection)
            .where(filter=FieldFilter(field, operator, value))
            .limit(limit)
        )
        result: List[Dict[str, Any]] = []
        for doc in query.stream():
            data = doc.to_dict() or {}
            data["id"] = doc.id
            result.append(data)
        return result

    def list_collections(self) -> List[str]:
        """Return the names of all top-level Firestore collections."""
        return [col.id for col in self._db.collections()]

    # ------------------------------------------------------------------
    # Write
    # ------------------------------------------------------------------

    def create_document(
        self,
        collection: str,
        data: Dict[str, Any],
        document_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Create a new document in *collection*.

        Parameters
        ----------
        collection:
            Target collection name.
        data:
            Document payload.
        document_id:
            Explicit ID.  When *None* a random UUID is generated.

        Returns
        -------
        dict
            The created document data with ``id`` injected.

        Raises
        ------
        ValueError
            When *collection* contains disallowed characters.
        """
        _validate_collection(collection)
        doc_id = document_id or str(uuid.uuid4())
        doc_ref = self._db.collection(collection).document(doc_id)
        doc_ref.set(data)
        logger.info("Created document %s/%s", collection, doc_id)
        return {**data, "id": doc_id}

    def update_document(
        self,
        collection: str,
        document_id: str,
        data: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Update (merge) fields on an existing document using *set(merge=True)*.

        Uses ``set(data, merge=True)`` rather than a separate read + update +
        re-read sequence to avoid TOCTOU races between the existence check and
        the write.  The method reads once (to verify the document exists before
        updating), then applies the merge and returns the combined data without
        a second network round-trip.

        Parameters
        ----------
        collection:
            Collection name.
        document_id:
            ID of the document to update.
        data:
            Fields to update/add.  Uses Firestore *merge* semantics so
            un-mentioned fields are preserved.

        Returns
        -------
        dict
            The merged document data (existing fields + updated fields).

        Raises
        ------
        ValueError
            When the document does not exist or *collection* is invalid.
        """
        _validate_collection(collection)
        doc_ref = self._db.collection(collection).document(document_id)
        snapshot = doc_ref.get()
        if not snapshot.exists:
            raise ValueError(
                f"Document '{document_id}' not found in collection '{collection}'"
            )
        # Merge the update onto the existing data in-memory to avoid a second
        # network read, then persist with merge=True.
        existing = snapshot.to_dict() or {}
        merged = {**existing, **data, "id": document_id}
        doc_ref.set(data, merge=True)
        logger.info("Updated document %s/%s", collection, document_id)
        return merged

    def delete_document(self, collection: str, document_id: str) -> None:
        """Delete a document.

        Parameters
        ----------
        collection:
            Collection name.
        document_id:
            ID of the document to delete.

        Raises
        ------
        ValueError
            When the document does not exist before deletion or *collection* is
            invalid.
        """
        _validate_collection(collection)
        doc_ref = self._db.collection(collection).document(document_id)
        if not doc_ref.get().exists:
            raise ValueError(
                f"Document '{document_id}' not found in collection '{collection}'"
            )
        doc_ref.delete()
        logger.info("Deleted document %s/%s", collection, document_id)


__all__ = ["FirestoreService"]
