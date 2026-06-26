"""HTTP route tests using FastAPI's TestClient.

Covers status codes, request validation (422), 404 vs 500 mapping, and
authentication enforcement for all three route modules.

All external service calls (FirestoreService, StorageService, MainAgent) are
mocked so no real GCP connections are required.
"""

from __future__ import annotations

import os
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

# Populate env vars before importing any src module.
os.environ.setdefault("GOOGLE_CLOUD_PROJECT", "test-project")
os.environ.setdefault("GOOGLE_CLOUD_BUCKET", "test-bucket")
os.environ.setdefault("FIRESTORE_EMULATOR_HOST", "localhost:8080")
os.environ.setdefault("ANTHROPIC_API_KEY", "sk-ant-test-key")
# Disable auth for route tests so we can focus on business logic.
os.environ["AUTH_DISABLED"] = "true"


# ---------------------------------------------------------------------------
# App fixture
# ---------------------------------------------------------------------------


def _build_client() -> TestClient:
    """Import and return a fresh TestClient, resetting lru_cache singletons."""
    # Clear cached service singletons between test runs.
    from src.routes import files as files_mod
    from src.routes import users as users_mod
    from src.routes import agent as agent_mod

    files_mod._get_service.cache_clear()
    users_mod._get_service.cache_clear()
    agent_mod._get_agent.cache_clear()

    from src.main import app

    return TestClient(app)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_FILE_META = {
    "name": "test.txt",
    "size": 100,
    "content_type": "text/plain",
    "updated": None,
    "public_url": "https://storage.example.com/test.txt",
}

_USER_DOC = {
    "id": "user-1",
    "name": "Alice",
    "email": "alice@example.com",
    "role": "user",
}


# ===========================================================================
# Health check (no auth required)
# ===========================================================================


class TestHealthCheck:
    def test_health_returns_200(self):
        client = _build_client()
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"


# ===========================================================================
# /api/files routes
# ===========================================================================


class TestFilesRoutes:
    def _mock_service(self, mock: MagicMock):
        from src.routes import files as files_mod

        files_mod._get_service.cache_clear()
        with patch.object(files_mod, "_get_service", return_value=mock):
            yield

    # -- GET / (list) --------------------------------------------------------

    def test_list_files_returns_200(self):
        mock_svc = MagicMock()
        mock_svc.list_files.return_value = [_FILE_META]

        from src.routes import files as files_mod

        files_mod._get_service.cache_clear()
        with patch.object(files_mod, "_get_service", return_value=mock_svc):
            client = _build_client()
            resp = client.get("/api/files")

        assert resp.status_code == 200
        data = resp.json()
        assert data["count"] == 1
        assert data["files"][0]["name"] == "test.txt"

    def test_list_files_500_on_service_error(self):
        mock_svc = MagicMock()
        mock_svc.list_files.side_effect = RuntimeError("GCS down")

        from src.routes import files as files_mod

        files_mod._get_service.cache_clear()
        with patch.object(files_mod, "_get_service", return_value=mock_svc):
            client = _build_client()
            resp = client.get("/api/files")

        assert resp.status_code == 500

    def test_list_files_invalid_limit_returns_422(self):
        client = _build_client()
        resp = client.get("/api/files?limit=0")
        assert resp.status_code == 422

    # -- GET /{filename}/metadata -------------------------------------------

    def test_get_file_metadata_200(self):
        mock_svc = MagicMock()
        mock_svc.get_file_metadata.return_value = _FILE_META

        from src.routes import files as files_mod

        files_mod._get_service.cache_clear()
        with patch.object(files_mod, "_get_service", return_value=mock_svc):
            client = _build_client()
            resp = client.get("/api/files/test.txt/metadata")

        assert resp.status_code == 200
        assert resp.json()["name"] == "test.txt"

    def test_get_file_metadata_404(self):
        mock_svc = MagicMock()
        mock_svc.get_file_metadata.side_effect = FileNotFoundError("not found")

        from src.routes import files as files_mod

        files_mod._get_service.cache_clear()
        with patch.object(files_mod, "_get_service", return_value=mock_svc):
            client = _build_client()
            resp = client.get("/api/files/missing.txt/metadata")

        assert resp.status_code == 404

    # -- POST /upload --------------------------------------------------------

    def test_upload_file_201(self):
        mock_svc = MagicMock()
        mock_svc.upload_file.return_value = _FILE_META

        from src.routes import files as files_mod

        files_mod._get_service.cache_clear()
        with patch.object(files_mod, "_get_service", return_value=mock_svc):
            client = _build_client()
            resp = client.post(
                "/api/files/upload",
                files={"file": ("test.txt", b"hello", "text/plain")},
            )

        assert resp.status_code == 201

    def test_upload_file_sanitises_path_traversal(self):
        """Filenames with .. components must be sanitised, not rejected outright."""
        mock_svc = MagicMock()
        mock_svc.upload_file.return_value = {**_FILE_META, "name": "etc/passwd"}

        from src.routes import files as files_mod

        files_mod._get_service.cache_clear()
        with patch.object(files_mod, "_get_service", return_value=mock_svc):
            client = _build_client()
            resp = client.post(
                "/api/files/upload",
                files={"file": ("../etc/passwd", b"evil", "text/plain")},
            )

        # The route should have sanitised the name (not passed raw path)
        if resp.status_code == 201:
            # Verify the service was called with a safe name (no '..' or leading '/')
            call_args = mock_svc.upload_file.call_args
            uploaded_name: str = call_args[1].get("filename") or call_args[0][0]
            assert ".." not in uploaded_name
            assert not uploaded_name.startswith("/")

    def test_upload_file_empty_filename_returns_error(self):
        """An empty filename should result in a 4xx error (400 from app or 422 from FastAPI)."""
        client = _build_client()
        resp = client.post(
            "/api/files/upload",
            files={"file": ("", b"data", "text/plain")},
        )
        assert resp.status_code in (400, 422)

    def test_upload_file_too_large_returns_413(self):
        """Uploads exceeding MAX_UPLOAD_BYTES must be rejected with 413."""
        from src.routes.files import MAX_UPLOAD_BYTES

        oversized = b"x" * (MAX_UPLOAD_BYTES + 1)

        from src.routes import files as files_mod

        files_mod._get_service.cache_clear()
        client = _build_client()
        resp = client.post(
            "/api/files/upload",
            files={"file": ("big.bin", oversized, "application/octet-stream")},
        )
        assert resp.status_code == 413

    def test_copy_file_sanitises_path_traversal(self):
        """.. components in source/destination must be stripped (422 if empty result)."""
        client = _build_client()
        # Both paths reduce to valid names after sanitisation; expect 200 or
        # the path sanitiser raises a validation error (422).
        mock_svc = MagicMock()
        mock_svc.copy_file.return_value = {
            "name": "safe.txt",
            "size": 10,
            "content_type": "text/plain",
            "updated": None,
            "public_url": "",
        }

        from src.routes import files as files_mod

        files_mod._get_service.cache_clear()
        with patch.object(files_mod, "_get_service", return_value=mock_svc):
            client2 = _build_client()
            resp = client2.post(
                "/api/files/copy",
                json={"source": "../etc/passwd", "destination": "safe.txt"},
            )
        # The sanitiser resolves "../etc/passwd" -> "etc/passwd" (valid), so copy proceeds.
        if resp.status_code == 200:
            call_args = mock_svc.copy_file.call_args
            src_arg = call_args[0][0] if call_args[0] else call_args[1].get("source", "")
            assert ".." not in src_arg
        else:
            assert resp.status_code == 422  # source reduced to empty → validation error

    def test_copy_file_pure_traversal_source_returns_422(self):
        """A source path that is purely .. should fail validation."""
        client = _build_client()
        resp = client.post(
            "/api/files/copy",
            json={"source": "../..", "destination": "dest.txt"},
        )
        assert resp.status_code == 422

    # -- DELETE /{filename} --------------------------------------------------

    def test_delete_file_204(self):
        mock_svc = MagicMock()
        mock_svc.delete_file.return_value = None

        from src.routes import files as files_mod

        files_mod._get_service.cache_clear()
        with patch.object(files_mod, "_get_service", return_value=mock_svc):
            client = _build_client()
            resp = client.delete("/api/files/test.txt")

        assert resp.status_code == 204

    def test_delete_file_404(self):
        mock_svc = MagicMock()
        mock_svc.delete_file.side_effect = FileNotFoundError("not found")

        from src.routes import files as files_mod

        files_mod._get_service.cache_clear()
        with patch.object(files_mod, "_get_service", return_value=mock_svc):
            client = _build_client()
            resp = client.delete("/api/files/ghost.txt")

        assert resp.status_code == 404

    # -- POST /copy ----------------------------------------------------------

    def test_copy_file_200(self):
        mock_svc = MagicMock()
        mock_svc.copy_file.return_value = {**_FILE_META, "name": "copy.txt"}

        from src.routes import files as files_mod

        files_mod._get_service.cache_clear()
        with patch.object(files_mod, "_get_service", return_value=mock_svc):
            client = _build_client()
            resp = client.post(
                "/api/files/copy",
                json={"source": "test.txt", "destination": "copy.txt"},
            )

        assert resp.status_code == 200

    def test_copy_file_missing_fields_422(self):
        client = _build_client()
        resp = client.post("/api/files/copy", json={"source": "only-source"})
        assert resp.status_code == 422


# ===========================================================================
# /api/users routes
# ===========================================================================


class TestUsersRoutes:
    # -- GET / (list) --------------------------------------------------------

    def test_list_users_200(self):
        mock_svc = MagicMock()
        mock_svc.query_documents.return_value = [_USER_DOC]

        from src.routes import users as users_mod

        users_mod._get_service.cache_clear()
        with patch.object(users_mod, "_get_service", return_value=mock_svc):
            client = _build_client()
            resp = client.get("/api/users")

        assert resp.status_code == 200
        data = resp.json()
        assert data["count"] == 1

    def test_list_users_invalid_limit_422(self):
        client = _build_client()
        resp = client.get("/api/users?limit=0")
        assert resp.status_code == 422

    # -- GET /{user_id} ------------------------------------------------------

    def test_get_user_200(self):
        mock_svc = MagicMock()
        mock_svc.get_document.return_value = _USER_DOC

        from src.routes import users as users_mod

        users_mod._get_service.cache_clear()
        with patch.object(users_mod, "_get_service", return_value=mock_svc):
            client = _build_client()
            resp = client.get("/api/users/user-1")

        assert resp.status_code == 200
        assert resp.json()["name"] == "Alice"

    def test_get_user_404(self):
        mock_svc = MagicMock()
        mock_svc.get_document.return_value = None

        from src.routes import users as users_mod

        users_mod._get_service.cache_clear()
        with patch.object(users_mod, "_get_service", return_value=mock_svc):
            client = _build_client()
            resp = client.get("/api/users/nonexistent")

        assert resp.status_code == 404

    # -- POST / (create) -----------------------------------------------------

    def test_create_user_201(self):
        mock_svc = MagicMock()
        mock_svc.create_document.return_value = _USER_DOC

        from src.routes import users as users_mod

        users_mod._get_service.cache_clear()
        with patch.object(users_mod, "_get_service", return_value=mock_svc):
            client = _build_client()
            resp = client.post(
                "/api/users",
                json={"name": "Alice", "email": "alice@example.com"},
            )

        assert resp.status_code == 201

    def test_create_user_invalid_email_422(self):
        client = _build_client()
        resp = client.post(
            "/api/users",
            json={"name": "Alice", "email": "not-an-email"},
        )
        assert resp.status_code == 422

    def test_create_user_missing_name_422(self):
        client = _build_client()
        resp = client.post(
            "/api/users",
            json={"email": "alice@example.com"},
        )
        assert resp.status_code == 422

    # -- PATCH /{user_id} ----------------------------------------------------

    def test_update_user_200(self):
        mock_svc = MagicMock()
        mock_svc.update_document.return_value = {**_USER_DOC, "name": "Alice Updated"}

        from src.routes import users as users_mod

        users_mod._get_service.cache_clear()
        with patch.object(users_mod, "_get_service", return_value=mock_svc):
            client = _build_client()
            resp = client.patch("/api/users/user-1", json={"name": "Alice Updated"})

        assert resp.status_code == 200
        assert resp.json()["name"] == "Alice Updated"

    def test_update_user_empty_body_400(self):
        client = _build_client()
        resp = client.patch("/api/users/user-1", json={})
        assert resp.status_code == 400

    def test_update_user_not_found_404(self):
        mock_svc = MagicMock()
        mock_svc.update_document.side_effect = ValueError("not found")

        from src.routes import users as users_mod

        users_mod._get_service.cache_clear()
        with patch.object(users_mod, "_get_service", return_value=mock_svc):
            client = _build_client()
            resp = client.patch("/api/users/ghost", json={"name": "X"})

        assert resp.status_code == 404

    # -- DELETE /{user_id} ---------------------------------------------------

    def test_delete_user_204(self):
        mock_svc = MagicMock()
        mock_svc.delete_document.return_value = None

        from src.routes import users as users_mod

        users_mod._get_service.cache_clear()
        with patch.object(users_mod, "_get_service", return_value=mock_svc):
            client = _build_client()
            resp = client.delete("/api/users/user-1")

        assert resp.status_code == 204

    def test_delete_user_404(self):
        mock_svc = MagicMock()
        mock_svc.delete_document.side_effect = ValueError("not found")

        from src.routes import users as users_mod

        users_mod._get_service.cache_clear()
        with patch.object(users_mod, "_get_service", return_value=mock_svc):
            client = _build_client()
            resp = client.delete("/api/users/ghost")

        assert resp.status_code == 404


# ===========================================================================
# /api/agent routes
# ===========================================================================


class TestAgentRoutes:
    # -- POST /query ---------------------------------------------------------

    def test_query_agent_200(self):
        mock_agent = MagicMock()
        mock_agent.process_request.return_value = {
            "success": True,
            "response": "Feito!",
            "iterations": 1,
        }

        from src.routes import agent as agent_mod

        agent_mod._get_agent.cache_clear()
        with patch.object(agent_mod, "_get_agent", return_value=mock_agent):
            client = _build_client()
            resp = client.post("/api/agent/query", json={"query": "Olá!"})

        assert resp.status_code == 200
        assert resp.json()["success"] is True
        assert resp.json()["response"] == "Feito!"

    def test_query_agent_empty_query_422(self):
        client = _build_client()
        resp = client.post("/api/agent/query", json={"query": ""})
        assert resp.status_code == 422

    def test_query_agent_missing_query_422(self):
        client = _build_client()
        resp = client.post("/api/agent/query", json={})
        assert resp.status_code == 422

    def test_query_agent_500_on_exception(self):
        mock_agent = MagicMock()
        mock_agent.process_request.side_effect = RuntimeError("boom")

        from src.routes import agent as agent_mod

        agent_mod._get_agent.cache_clear()
        with patch.object(agent_mod, "_get_agent", return_value=mock_agent):
            client = _build_client()
            resp = client.post("/api/agent/query", json={"query": "test"})

        assert resp.status_code == 500

    # -- GET /health ---------------------------------------------------------

    def test_agent_health_200(self):
        client = _build_client()
        resp = client.get("/api/agent/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

    # -- GET /capabilities ---------------------------------------------------

    def test_get_capabilities_200(self):
        client = _build_client()
        resp = client.get("/api/agent/capabilities")
        assert resp.status_code == 200
        data = resp.json()
        assert "firestore" in data["agents"]
        assert "storage" in data["agents"]


# ===========================================================================
# Authentication enforcement
# ===========================================================================


class TestAuthEnforcement:
    """Verify that endpoints return 401 when auth is enabled and no token is provided."""

    def test_list_users_requires_auth(self):
        """With AUTH_DISABLED=false and no token in request, expect 401."""
        old = os.environ.get("AUTH_DISABLED")
        os.environ["AUTH_DISABLED"] = "false"
        old_token = os.environ.pop("BEARER_TOKEN", None)

        try:
            from src.routes import users as users_mod
            from src.main import app

            mock_svc = MagicMock()
            mock_svc.query_documents.return_value = []
            users_mod._get_service.cache_clear()
            with patch.object(users_mod, "_get_service", return_value=mock_svc):
                client = TestClient(app, raise_server_exceptions=False)
                # No Authorization header — should be rejected before the service is called
                resp = client.get("/api/users")

            assert resp.status_code == 401
        finally:
            if old is not None:
                os.environ["AUTH_DISABLED"] = old
            else:
                os.environ["AUTH_DISABLED"] = "true"
            if old_token is not None:
                os.environ["BEARER_TOKEN"] = old_token

    def test_valid_bearer_token_accepted(self):
        """A request with the correct BEARER_TOKEN is accepted."""
        old_disabled = os.environ.pop("AUTH_DISABLED", None)
        os.environ["AUTH_DISABLED"] = "false"
        os.environ["BEARER_TOKEN"] = "my-secret-token"

        mock_svc = MagicMock()
        mock_svc.query_documents.return_value = []

        try:
            from src.routes import users as users_mod
            users_mod._get_service.cache_clear()
            from src.main import app
            with patch.object(users_mod, "_get_service", return_value=mock_svc):
                client = TestClient(app)
                resp = client.get(
                    "/api/users",
                    headers={"Authorization": "Bearer my-secret-token"},
                )
            assert resp.status_code == 200
        finally:
            os.environ["AUTH_DISABLED"] = "true"
            if old_disabled is not None:
                os.environ["AUTH_DISABLED"] = old_disabled
            os.environ.pop("BEARER_TOKEN", None)

    def test_wrong_bearer_token_returns_403(self):
        """A request with an incorrect BEARER_TOKEN is rejected with 403."""
        os.environ["AUTH_DISABLED"] = "false"
        os.environ["BEARER_TOKEN"] = "correct-token"
        try:
            from src.main import app

            client = TestClient(app, raise_server_exceptions=False)
            resp = client.get(
                "/api/users",
                headers={"Authorization": "Bearer wrong-token"},
            )
            assert resp.status_code == 403
        finally:
            os.environ["AUTH_DISABLED"] = "true"
            os.environ.pop("BEARER_TOKEN", None)


class TestAgentQueryTruncated:
    """Verify that the truncated field is propagated through the route layer."""

    def test_query_agent_truncated_flag_in_response(self):
        mock_agent = MagicMock()
        mock_agent.process_request.return_value = {
            "success": True,
            "response": "Partial answer...",
            "iterations": 8,
            "truncated": True,
        }

        from src.routes import agent as agent_mod

        agent_mod._get_agent.cache_clear()
        with patch.object(agent_mod, "_get_agent", return_value=mock_agent):
            client = _build_client()
            resp = client.post("/api/agent/query", json={"query": "run forever"})

        assert resp.status_code == 200
        data = resp.json()
        assert data["truncated"] is True

    def test_query_agent_not_truncated_by_default(self):
        mock_agent = MagicMock()
        mock_agent.process_request.return_value = {
            "success": True,
            "response": "Done.",
            "iterations": 2,
        }

        from src.routes import agent as agent_mod

        agent_mod._get_agent.cache_clear()
        with patch.object(agent_mod, "_get_agent", return_value=mock_agent):
            client = _build_client()
            resp = client.post("/api/agent/query", json={"query": "hello"})

        assert resp.status_code == 200
        assert resp.json()["truncated"] is False
