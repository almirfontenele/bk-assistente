"""Tests for tool definition schemas and service-level tool dispatch.

Validates that:
- Tool definition lists are well-formed (name, description, input_schema).
- Each tool in FIRESTORE_TOOLS and STORAGE_TOOLS has the correct required fields.
- FirestoreService and StorageService methods behave correctly with mock clients.
"""

from __future__ import annotations

import os
from unittest.mock import MagicMock, patch, PropertyMock

import pytest

os.environ.setdefault("GOOGLE_CLOUD_PROJECT", "test-project")
os.environ.setdefault("GOOGLE_CLOUD_BUCKET", "test-bucket")
os.environ.setdefault("FIRESTORE_EMULATOR_HOST", "localhost:8080")
os.environ.setdefault("ANTHROPIC_API_KEY", "sk-ant-test-key")


# ---------------------------------------------------------------------------
# Tool schema validation
# ---------------------------------------------------------------------------


class TestFirestoreToolSchemas:
    """Validate the structure of FIRESTORE_TOOLS definitions."""

    def test_all_tools_have_required_keys(self):
        from src.tools.firestore_tools import FIRESTORE_TOOLS

        for tool in FIRESTORE_TOOLS:
            assert "name" in tool, f"Tool missing 'name': {tool}"
            assert "description" in tool, f"Tool '{tool['name']}' missing 'description'"
            assert "input_schema" in tool, f"Tool '{tool['name']}' missing 'input_schema'"
            schema = tool["input_schema"]
            assert schema.get("type") == "object", f"Tool '{tool['name']}' schema type must be 'object'"
            assert "properties" in schema, f"Tool '{tool['name']}' schema missing 'properties'"

    def test_expected_tool_names(self):
        from src.tools.firestore_tools import FIRESTORE_TOOLS

        names = {t["name"] for t in FIRESTORE_TOOLS}
        expected = {
            "query_documents",
            "get_document",
            "create_document",
            "update_document",
            "delete_document",
            "list_collections",
        }
        assert expected == names

    def test_query_documents_required_fields(self):
        from src.tools.firestore_tools import FIRESTORE_TOOLS

        tool = next(t for t in FIRESTORE_TOOLS if t["name"] == "query_documents")
        assert "collection" in tool["input_schema"]["required"]

    def test_create_document_required_fields(self):
        from src.tools.firestore_tools import FIRESTORE_TOOLS

        tool = next(t for t in FIRESTORE_TOOLS if t["name"] == "create_document")
        required = tool["input_schema"]["required"]
        assert "collection" in required
        assert "data" in required

    def test_update_document_required_fields(self):
        from src.tools.firestore_tools import FIRESTORE_TOOLS

        tool = next(t for t in FIRESTORE_TOOLS if t["name"] == "update_document")
        required = tool["input_schema"]["required"]
        assert "collection" in required
        assert "document_id" in required
        assert "data" in required

    def test_delete_document_required_fields(self):
        from src.tools.firestore_tools import FIRESTORE_TOOLS

        tool = next(t for t in FIRESTORE_TOOLS if t["name"] == "delete_document")
        required = tool["input_schema"]["required"]
        assert "collection" in required
        assert "document_id" in required

    def test_list_collections_no_required_fields(self):
        from src.tools.firestore_tools import FIRESTORE_TOOLS

        tool = next(t for t in FIRESTORE_TOOLS if t["name"] == "list_collections")
        assert tool["input_schema"].get("required", []) == []


class TestStorageToolSchemas:
    """Validate the structure of STORAGE_TOOLS definitions."""

    def test_all_tools_have_required_keys(self):
        from src.tools.storage_tools import STORAGE_TOOLS

        for tool in STORAGE_TOOLS:
            assert "name" in tool
            assert "description" in tool
            assert "input_schema" in tool
            schema = tool["input_schema"]
            assert schema.get("type") == "object"
            assert "properties" in schema

    def test_expected_tool_names(self):
        from src.tools.storage_tools import STORAGE_TOOLS

        names = {t["name"] for t in STORAGE_TOOLS}
        expected = {"list_files", "get_file_metadata", "get_signed_url", "delete_file", "copy_file"}
        assert expected == names

    def test_get_signed_url_required_fields(self):
        from src.tools.storage_tools import STORAGE_TOOLS

        tool = next(t for t in STORAGE_TOOLS if t["name"] == "get_signed_url")
        assert "filename" in tool["input_schema"]["required"]

    def test_copy_file_required_fields(self):
        from src.tools.storage_tools import STORAGE_TOOLS

        tool = next(t for t in STORAGE_TOOLS if t["name"] == "copy_file")
        required = tool["input_schema"]["required"]
        assert "source" in required
        assert "destination" in required

    def test_list_files_no_required_fields(self):
        from src.tools.storage_tools import STORAGE_TOOLS

        tool = next(t for t in STORAGE_TOOLS if t["name"] == "list_files")
        assert tool["input_schema"].get("required", []) == []


# ---------------------------------------------------------------------------
# FirestoreService unit tests (with mocked Firestore client)
# ---------------------------------------------------------------------------


def _make_snapshot(exists: bool, data: dict, doc_id: str = "doc-1") -> MagicMock:
    snap = MagicMock()
    snap.exists = exists
    snap.to_dict.return_value = data if exists else {}
    snap.id = doc_id
    return snap


class TestFirestoreService:
    """Unit tests for FirestoreService with a mocked Firestore client."""

    def _make_service(self, mock_db: MagicMock):
        from src.services.firestore_service import FirestoreService

        return FirestoreService(client=mock_db)

    def _mock_collection(self, mock_db: MagicMock, snapshots: list) -> MagicMock:
        """Wire up mock_db.collection().document().get() chain."""
        col_ref = MagicMock()
        mock_db.collection.return_value = col_ref
        return col_ref

    def test_get_document_found(self):
        mock_db = MagicMock()
        snap = _make_snapshot(True, {"name": "Alice"}, "u1")
        mock_db.collection.return_value.document.return_value.get.return_value = snap

        svc = self._make_service(mock_db)
        result = svc.get_document("users", "u1")

        assert result is not None
        assert result["name"] == "Alice"
        assert result["id"] == "u1"

    def test_get_document_not_found(self):
        mock_db = MagicMock()
        snap = _make_snapshot(False, {})
        mock_db.collection.return_value.document.return_value.get.return_value = snap

        svc = self._make_service(mock_db)
        result = svc.get_document("users", "missing")

        assert result is None

    def test_create_document_auto_id(self):
        mock_db = MagicMock()
        svc = self._make_service(mock_db)

        data = {"name": "Bob", "email": "bob@example.com"}
        result = svc.create_document("users", data)

        assert result["name"] == "Bob"
        assert "id" in result
        mock_db.collection.return_value.document.return_value.set.assert_called_once_with(data)

    def test_create_document_explicit_id(self):
        mock_db = MagicMock()
        svc = self._make_service(mock_db)

        result = svc.create_document("products", {"name": "Widget"}, document_id="prod-99")

        assert result["id"] == "prod-99"

    def test_update_document_success(self):
        mock_db = MagicMock()
        doc_ref = mock_db.collection.return_value.document.return_value
        # update_document reads once to verify existence, then calls set(merge=True).
        # No second network read is performed (merged result is computed in-memory).
        existing_snap = _make_snapshot(True, {"name": "Alice"}, "u1")
        doc_ref.get.return_value = existing_snap

        svc = self._make_service(mock_db)
        result = svc.update_document("users", "u1", {"name": "Alice Updated"})

        assert result["name"] == "Alice Updated"
        # set(data, merge=True) is used instead of update() to avoid TOCTOU races.
        doc_ref.set.assert_called_once_with({"name": "Alice Updated"}, merge=True)

    def test_update_document_not_found_raises(self):
        mock_db = MagicMock()
        doc_ref = mock_db.collection.return_value.document.return_value
        doc_ref.get.return_value = _make_snapshot(False, {})

        svc = self._make_service(mock_db)

        with pytest.raises(ValueError, match="not found"):
            svc.update_document("users", "ghost", {"name": "x"})

    def test_delete_document_success(self):
        mock_db = MagicMock()
        doc_ref = mock_db.collection.return_value.document.return_value
        doc_ref.get.return_value = _make_snapshot(True, {"name": "Alice"}, "u1")

        svc = self._make_service(mock_db)
        svc.delete_document("users", "u1")

        doc_ref.delete.assert_called_once()

    def test_delete_document_not_found_raises(self):
        mock_db = MagicMock()
        doc_ref = mock_db.collection.return_value.document.return_value
        doc_ref.get.return_value = _make_snapshot(False, {})

        svc = self._make_service(mock_db)

        with pytest.raises(ValueError, match="not found"):
            svc.delete_document("products", "ghost")

    def test_query_documents_with_filter(self):
        mock_db = MagicMock()
        snap1 = _make_snapshot(True, {"name": "Alice", "role": "admin"}, "u1")
        snap2 = _make_snapshot(True, {"name": "Bob", "role": "admin"}, "u2")

        # Chain: .collection().where().limit().stream()
        mock_db.collection.return_value.where.return_value.limit.return_value.stream.return_value = iter(
            [snap1, snap2]
        )

        svc = self._make_service(mock_db)
        results = svc.query_documents("users", field="role", operator="==", value="admin")

        assert len(results) == 2
        assert results[0]["id"] == "u1"

    def test_query_documents_invalid_operator_raises(self):
        mock_db = MagicMock()
        svc = self._make_service(mock_db)

        with pytest.raises(ValueError, match="Invalid operator"):
            svc.query_documents("users", field="name", operator="LIKE", value="Alice")

    def test_list_collections(self):
        mock_db = MagicMock()
        col1, col2 = MagicMock(), MagicMock()
        col1.id = "users"
        col2.id = "orders"
        mock_db.collections.return_value = [col1, col2]

        svc = self._make_service(mock_db)
        result = svc.list_collections()

        assert result == ["users", "orders"]


# ---------------------------------------------------------------------------
# StorageService unit tests (with mocked bucket)
# ---------------------------------------------------------------------------


def _make_blob(name: str, size: int = 100, exists: bool = True) -> MagicMock:
    blob = MagicMock()
    blob.name = name
    blob.size = size
    blob.content_type = "application/octet-stream"
    blob.updated = None
    blob.public_url = f"https://storage.example.com/{name}"
    blob.exists.return_value = exists
    return blob


class TestStorageService:
    """Unit tests for StorageService with a mocked GCS bucket."""

    def _make_service(self, mock_bucket: MagicMock):
        from src.services.storage_service import StorageService

        return StorageService(bucket=mock_bucket)

    def test_list_files_returns_list(self):
        mock_bucket = MagicMock()
        b1 = _make_blob("a.txt")
        b2 = _make_blob("b.pdf")
        mock_bucket.list_blobs.return_value = iter([b1, b2])

        svc = self._make_service(mock_bucket)
        files = svc.list_files()

        assert len(files) == 2
        assert files[0]["name"] == "a.txt"

    def test_list_files_with_prefix(self):
        mock_bucket = MagicMock()
        mock_bucket.list_blobs.return_value = iter([])

        svc = self._make_service(mock_bucket)
        svc.list_files(prefix="uploads/", limit=10)

        mock_bucket.list_blobs.assert_called_once_with(prefix="uploads/", max_results=10)

    def test_get_file_metadata(self):
        mock_bucket = MagicMock()
        blob = _make_blob("report.pdf", size=2048)
        mock_bucket.blob.return_value = blob

        svc = self._make_service(mock_bucket)
        metadata = svc.get_file_metadata("report.pdf")

        assert metadata["name"] == "report.pdf"
        assert metadata["size"] == 2048
        blob.reload.assert_called_once()

    def test_get_signed_url_success(self):
        mock_bucket = MagicMock()
        blob = _make_blob("image.png")
        blob.generate_signed_url.return_value = "https://signed.url/image.png?token=xyz"
        mock_bucket.blob.return_value = blob

        svc = self._make_service(mock_bucket)
        url = svc.get_signed_url("image.png", expiration_hours=2)

        assert "signed.url" in url
        blob.generate_signed_url.assert_called_once()

    def test_get_signed_url_file_not_found(self):
        from google.api_core.exceptions import NotFound

        mock_bucket = MagicMock()
        blob = _make_blob("missing.pdf", exists=False)
        # generate_signed_url now raises NotFound when the blob is absent.
        blob.generate_signed_url.side_effect = NotFound("missing.pdf")
        mock_bucket.blob.return_value = blob

        svc = self._make_service(mock_bucket)

        with pytest.raises(FileNotFoundError):
            svc.get_signed_url("missing.pdf")

    def test_get_signed_url_invalid_expiration(self):
        mock_bucket = MagicMock()
        svc = self._make_service(mock_bucket)

        with pytest.raises(ValueError, match="expiration_hours"):
            svc.get_signed_url("file.txt", expiration_hours=200)

    def test_upload_file(self):
        mock_bucket = MagicMock()
        blob = _make_blob("upload.txt")
        mock_bucket.blob.return_value = blob

        svc = self._make_service(mock_bucket)
        result = svc.upload_file("upload.txt", b"hello world", "text/plain")

        blob.upload_from_string.assert_called_once_with(b"hello world", content_type="text/plain")
        assert result["name"] == "upload.txt"

    def test_delete_file_success(self):
        mock_bucket = MagicMock()
        blob = _make_blob("delete-me.txt")
        mock_bucket.blob.return_value = blob

        svc = self._make_service(mock_bucket)
        svc.delete_file("delete-me.txt")

        blob.delete.assert_called_once()

    def test_delete_file_not_found(self):
        from google.api_core.exceptions import NotFound

        mock_bucket = MagicMock()
        blob = _make_blob("ghost.txt", exists=False)
        # New implementation calls blob.delete() directly and catches NotFound.
        blob.delete.side_effect = NotFound("ghost.txt")
        mock_bucket.blob.return_value = blob

        svc = self._make_service(mock_bucket)

        with pytest.raises(FileNotFoundError):
            svc.delete_file("ghost.txt")

    def test_copy_file_success(self):
        mock_bucket = MagicMock()
        src_blob = _make_blob("src.txt")
        dest_blob = _make_blob("dst.txt")
        mock_bucket.blob.return_value = src_blob
        mock_bucket.copy_blob.return_value = dest_blob

        svc = self._make_service(mock_bucket)
        result = svc.copy_file("src.txt", "dst.txt")

        mock_bucket.copy_blob.assert_called_once_with(src_blob, mock_bucket, "dst.txt")
        assert result["name"] == "dst.txt"

    def test_copy_file_source_not_found(self):
        from google.api_core.exceptions import NotFound

        mock_bucket = MagicMock()
        blob = _make_blob("missing.txt", exists=False)
        # New implementation catches NotFound from copy_blob, not from exists().
        mock_bucket.blob.return_value = blob
        mock_bucket.copy_blob.side_effect = NotFound("missing.txt")

        svc = self._make_service(mock_bucket)

        with pytest.raises(FileNotFoundError):
            svc.copy_file("missing.txt", "dest.txt")
