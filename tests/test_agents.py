"""Tests for agent classes.

All Anthropic API calls and Firestore/Storage service calls are mocked so that
no network connections are required.
"""

from __future__ import annotations

import os
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

# Set required env vars before importing any src module.
os.environ.setdefault("GOOGLE_CLOUD_PROJECT", "test-project")
os.environ.setdefault("GOOGLE_CLOUD_BUCKET", "test-bucket")
os.environ.setdefault("FIRESTORE_EMULATOR_HOST", "localhost:8080")
os.environ.setdefault("ANTHROPIC_API_KEY", "sk-ant-test-key")


# ---------------------------------------------------------------------------
# Helpers to build fake Anthropic responses
# ---------------------------------------------------------------------------


def _text_block(text: str) -> SimpleNamespace:
    return SimpleNamespace(type="text", text=text)


def _tool_use_block(tool_id: str, name: str, input_data: dict) -> SimpleNamespace:
    return SimpleNamespace(type="tool_use", id=tool_id, name=name, input=input_data)


def _make_response(content: list, stop_reason: str = "end_turn") -> SimpleNamespace:
    return SimpleNamespace(content=content, stop_reason=stop_reason)


# ---------------------------------------------------------------------------
# FirestoreSubagent tests
# ---------------------------------------------------------------------------


class TestFirestoreSubagent:
    """Unit tests for FirestoreSubagent."""

    def _make_agent(self, mock_client: MagicMock, mock_service: MagicMock):
        from src.agents.firestore_subagent import FirestoreSubagent

        return FirestoreSubagent(client=mock_client, service=mock_service)

    def test_process_query_returns_text_on_end_turn(self):
        """When Claude returns end_turn immediately, the text is forwarded."""
        mock_client = MagicMock()
        mock_service = MagicMock()
        mock_client.messages.create.return_value = _make_response(
            [_text_block("Encontrei 3 usuários.")], stop_reason="end_turn"
        )

        agent = self._make_agent(mock_client, mock_service)
        result = agent.process_query("Liste os usuários.")

        assert result["success"] is True
        assert "3 usuários" in result["result"]
        assert result["stop_reason"] == "end_turn"

    def test_process_query_executes_tool_call(self):
        """Agent drives the tool-use loop for query_documents."""
        mock_client = MagicMock()
        mock_service = MagicMock()

        docs = [{"id": "1", "name": "Alice", "email": "alice@example.com"}]
        mock_service.query_documents.return_value = docs

        # First response: tool_use -> query_documents
        first_resp = _make_response(
            [_tool_use_block("tu-1", "query_documents", {"collection": "users"})],
            stop_reason="tool_use",
        )
        # Second response: final text
        second_resp = _make_response([_text_block("Há 1 usuário: Alice.")], stop_reason="end_turn")
        mock_client.messages.create.side_effect = [first_resp, second_resp]

        agent = self._make_agent(mock_client, mock_service)
        result = agent.process_query("Quantos usuários existem?")

        assert result["success"] is True
        assert "Alice" in result["result"]
        mock_service.query_documents.assert_called_once_with(
            collection="users", field=None, operator="==", value=None, limit=20
        )

    def test_process_query_handles_get_document(self):
        """Tool get_document is dispatched and returns document data."""
        mock_client = MagicMock()
        mock_service = MagicMock()
        mock_service.get_document.return_value = {"id": "abc", "name": "Bob"}

        first_resp = _make_response(
            [_tool_use_block("tu-2", "get_document", {"collection": "users", "document_id": "abc"})],
            stop_reason="tool_use",
        )
        second_resp = _make_response([_text_block("Documento encontrado: Bob.")], stop_reason="end_turn")
        mock_client.messages.create.side_effect = [first_resp, second_resp]

        agent = self._make_agent(mock_client, mock_service)
        result = agent.process_query("Mostre o usuário abc.")

        assert result["success"] is True
        mock_service.get_document.assert_called_once_with("users", "abc")

    def test_process_query_handles_missing_document(self):
        """get_document returns not-found payload when service returns None."""
        mock_client = MagicMock()
        mock_service = MagicMock()
        mock_service.get_document.return_value = None

        first_resp = _make_response(
            [_tool_use_block("tu-3", "get_document", {"collection": "users", "document_id": "xyz"})],
            stop_reason="tool_use",
        )
        second_resp = _make_response([_text_block("Não encontrado.")], stop_reason="end_turn")
        mock_client.messages.create.side_effect = [first_resp, second_resp]

        agent = self._make_agent(mock_client, mock_service)
        result = agent.process_query("Busque o usuário xyz.")

        assert result["success"] is True

    def test_process_query_handles_create_document(self):
        """Tool create_document calls service and returns created doc."""
        mock_client = MagicMock()
        mock_service = MagicMock()
        new_doc = {"id": "new-1", "name": "Carol"}
        mock_service.create_document.return_value = new_doc

        first_resp = _make_response(
            [
                _tool_use_block(
                    "tu-4",
                    "create_document",
                    {"collection": "users", "data": {"name": "Carol"}},
                )
            ],
            stop_reason="tool_use",
        )
        second_resp = _make_response([_text_block("Carol criada.")], stop_reason="end_turn")
        mock_client.messages.create.side_effect = [first_resp, second_resp]

        agent = self._make_agent(mock_client, mock_service)
        result = agent.process_query("Crie a usuária Carol.")

        assert result["success"] is True
        mock_service.create_document.assert_called_once()

    def test_process_query_handles_update_document(self):
        mock_client = MagicMock()
        mock_service = MagicMock()
        mock_service.update_document.return_value = {"id": "u1", "name": "Dave Updated"}

        first_resp = _make_response(
            [
                _tool_use_block(
                    "tu-5",
                    "update_document",
                    {"collection": "users", "document_id": "u1", "data": {"name": "Dave Updated"}},
                )
            ],
            stop_reason="tool_use",
        )
        second_resp = _make_response([_text_block("Atualizado.")], stop_reason="end_turn")
        mock_client.messages.create.side_effect = [first_resp, second_resp]

        agent = self._make_agent(mock_client, mock_service)
        result = agent.process_query("Atualize o nome do usuário u1.")

        assert result["success"] is True

    def test_process_query_handles_delete_document(self):
        mock_client = MagicMock()
        mock_service = MagicMock()
        mock_service.delete_document.return_value = None

        first_resp = _make_response(
            [_tool_use_block("tu-6", "delete_document", {"collection": "users", "document_id": "u2"})],
            stop_reason="tool_use",
        )
        second_resp = _make_response([_text_block("Deletado.")], stop_reason="end_turn")
        mock_client.messages.create.side_effect = [first_resp, second_resp]

        agent = self._make_agent(mock_client, mock_service)
        result = agent.process_query("Exclua o usuário u2.")

        assert result["success"] is True

    def test_process_query_handles_list_collections(self):
        mock_client = MagicMock()
        mock_service = MagicMock()
        mock_service.list_collections.return_value = ["users", "orders"]

        first_resp = _make_response(
            [_tool_use_block("tu-7", "list_collections", {})],
            stop_reason="tool_use",
        )
        second_resp = _make_response([_text_block("Coleções: users, orders.")], stop_reason="end_turn")
        mock_client.messages.create.side_effect = [first_resp, second_resp]

        agent = self._make_agent(mock_client, mock_service)
        result = agent.process_query("Quais são as coleções disponíveis?")

        assert result["success"] is True

    def test_process_query_returns_error_on_exception(self):
        """Exception from Anthropic client is caught and returned as error."""
        mock_client = MagicMock()
        mock_client.messages.create.side_effect = RuntimeError("API unavailable")
        mock_service = MagicMock()

        from src.agents.firestore_subagent import FirestoreSubagent

        agent = FirestoreSubagent(client=mock_client, service=mock_service)
        result = agent.process_query("Qualquer coisa.")

        assert result["success"] is False
        assert "API unavailable" in result["error"]


# ---------------------------------------------------------------------------
# StorageSubagent tests
# ---------------------------------------------------------------------------


class TestStorageSubagent:
    """Unit tests for StorageSubagent."""

    def _make_agent(self, mock_client: MagicMock, mock_service: MagicMock):
        from src.agents.storage_subagent import StorageSubagent

        return StorageSubagent(client=mock_client, service=mock_service)

    def test_process_query_list_files(self):
        mock_client = MagicMock()
        mock_service = MagicMock()
        mock_service.list_files.return_value = [
            {"name": "report.pdf", "size": 1024, "content_type": "application/pdf", "updated": None, "public_url": ""}
        ]

        first_resp = _make_response(
            [_tool_use_block("tu-10", "list_files", {"prefix": "", "limit": 50})],
            stop_reason="tool_use",
        )
        second_resp = _make_response([_text_block("1 arquivo encontrado: report.pdf.")], stop_reason="end_turn")
        mock_client.messages.create.side_effect = [first_resp, second_resp]

        agent = self._make_agent(mock_client, mock_service)
        result = agent.process_query("Liste os arquivos.")

        assert result["success"] is True
        assert "report.pdf" in result["result"]

    def test_process_query_get_file_metadata(self):
        mock_client = MagicMock()
        mock_service = MagicMock()
        mock_service.get_file_metadata.return_value = {
            "name": "data.csv", "size": 512, "content_type": "text/csv", "updated": None, "public_url": ""
        }

        first_resp = _make_response(
            [_tool_use_block("tu-11", "get_file_metadata", {"filename": "data.csv"})],
            stop_reason="tool_use",
        )
        second_resp = _make_response([_text_block("data.csv tem 512 bytes.")], stop_reason="end_turn")
        mock_client.messages.create.side_effect = [first_resp, second_resp]

        agent = self._make_agent(mock_client, mock_service)
        result = agent.process_query("Metadados de data.csv?")

        assert result["success"] is True

    def test_process_query_get_signed_url(self):
        mock_client = MagicMock()
        mock_service = MagicMock()
        mock_service.get_signed_url.return_value = "https://signed.url/file?token=abc"

        first_resp = _make_response(
            [_tool_use_block("tu-12", "get_signed_url", {"filename": "img.png", "expiration_hours": 2})],
            stop_reason="tool_use",
        )
        second_resp = _make_response([_text_block("URL gerada com sucesso.")], stop_reason="end_turn")
        mock_client.messages.create.side_effect = [first_resp, second_resp]

        agent = self._make_agent(mock_client, mock_service)
        result = agent.process_query("Gere URL para img.png.")

        assert result["success"] is True

    def test_process_query_delete_file(self):
        mock_client = MagicMock()
        mock_service = MagicMock()
        mock_service.delete_file.return_value = None

        first_resp = _make_response(
            [_tool_use_block("tu-13", "delete_file", {"filename": "old.log"})],
            stop_reason="tool_use",
        )
        second_resp = _make_response([_text_block("Arquivo deletado.")], stop_reason="end_turn")
        mock_client.messages.create.side_effect = [first_resp, second_resp]

        agent = self._make_agent(mock_client, mock_service)
        result = agent.process_query("Delete old.log.")

        assert result["success"] is True

    def test_process_query_copy_file(self):
        mock_client = MagicMock()
        mock_service = MagicMock()
        mock_service.copy_file.return_value = {
            "name": "backup/report.pdf", "size": 1024, "content_type": "application/pdf",
            "updated": None, "public_url": ""
        }

        first_resp = _make_response(
            [_tool_use_block("tu-14", "copy_file", {"source": "report.pdf", "destination": "backup/report.pdf"})],
            stop_reason="tool_use",
        )
        second_resp = _make_response([_text_block("Arquivo copiado.")], stop_reason="end_turn")
        mock_client.messages.create.side_effect = [first_resp, second_resp]

        agent = self._make_agent(mock_client, mock_service)
        result = agent.process_query("Copie report.pdf para backup/.")

        assert result["success"] is True

    def test_process_query_returns_error_on_exception(self):
        mock_client = MagicMock()
        mock_client.messages.create.side_effect = ConnectionError("No connection")
        mock_service = MagicMock()

        from src.agents.storage_subagent import StorageSubagent

        agent = StorageSubagent(client=mock_client, service=mock_service)
        result = agent.process_query("Liste arquivos.")

        assert result["success"] is False
        assert "No connection" in result["error"]


# ---------------------------------------------------------------------------
# MainAgent tests
# ---------------------------------------------------------------------------


class TestMainAgent:
    """Unit tests for MainAgent."""

    def _make_agent(
        self,
        mock_client: MagicMock,
        mock_firestore_agent: MagicMock,
        mock_storage_agent: MagicMock,
    ):
        from src.agents.main_agent import MainAgent

        return MainAgent(
            client=mock_client,
            firestore_agent=mock_firestore_agent,
            storage_agent=mock_storage_agent,
        )

    def test_process_request_no_delegation(self):
        """When Claude responds directly (end_turn), no sub-agent is called."""
        mock_client = MagicMock()
        mock_fs = MagicMock()
        mock_st = MagicMock()
        mock_client.messages.create.return_value = _make_response(
            [_text_block("Olá! Como posso ajudar?")], stop_reason="end_turn"
        )

        agent = self._make_agent(mock_client, mock_fs, mock_st)
        result = agent.process_request("Olá!")

        assert result["success"] is True
        assert result["iterations"] == 0
        mock_fs.process_query.assert_not_called()
        mock_st.process_query.assert_not_called()

    def test_process_request_delegates_to_firestore(self):
        """Delegation to firestore agent is forwarded correctly."""
        mock_client = MagicMock()
        mock_fs = MagicMock()
        mock_st = MagicMock()

        mock_fs.process_query.return_value = {"success": True, "result": "3 usuários encontrados."}

        first_resp = _make_response(
            [_tool_use_block("tu-20", "delegate_to_firestore_agent", {"task": "Liste os usuários"})],
            stop_reason="tool_use",
        )
        second_resp = _make_response([_text_block("Há 3 usuários.")], stop_reason="end_turn")
        mock_client.messages.create.side_effect = [first_resp, second_resp]

        agent = self._make_agent(mock_client, mock_fs, mock_st)
        result = agent.process_request("Quantos usuários temos?")

        assert result["success"] is True
        assert result["iterations"] == 1
        mock_fs.process_query.assert_called_once_with("Liste os usuários")
        mock_st.process_query.assert_not_called()

    def test_process_request_delegates_to_storage(self):
        """Delegation to storage agent is forwarded correctly."""
        mock_client = MagicMock()
        mock_fs = MagicMock()
        mock_st = MagicMock()

        mock_st.process_query.return_value = {"success": True, "result": "2 arquivos."}

        first_resp = _make_response(
            [_tool_use_block("tu-21", "delegate_to_storage_agent", {"task": "Liste os arquivos"})],
            stop_reason="tool_use",
        )
        second_resp = _make_response([_text_block("2 arquivos no storage.")], stop_reason="end_turn")
        mock_client.messages.create.side_effect = [first_resp, second_resp]

        agent = self._make_agent(mock_client, mock_fs, mock_st)
        result = agent.process_request("Quais arquivos existem?")

        assert result["success"] is True
        assert result["iterations"] == 1
        mock_st.process_query.assert_called_once()

    def test_process_request_delegates_to_both(self):
        """A complex request can trigger both sub-agents in two iterations."""
        mock_client = MagicMock()
        mock_fs = MagicMock()
        mock_st = MagicMock()

        mock_fs.process_query.return_value = {"success": True, "result": "Usuário criado."}
        mock_st.process_query.return_value = {"success": True, "result": "Arquivo listado."}

        resp1 = _make_response(
            [_tool_use_block("tu-30", "delegate_to_firestore_agent", {"task": "Crie usuário"})],
            stop_reason="tool_use",
        )
        resp2 = _make_response(
            [_tool_use_block("tu-31", "delegate_to_storage_agent", {"task": "Liste arquivos"})],
            stop_reason="tool_use",
        )
        resp3 = _make_response([_text_block("Feito! Usuário criado e arquivos listados.")], stop_reason="end_turn")
        mock_client.messages.create.side_effect = [resp1, resp2, resp3]

        agent = self._make_agent(mock_client, mock_fs, mock_st)
        result = agent.process_request("Crie um usuário e liste os arquivos.")

        assert result["success"] is True
        assert result["iterations"] == 2

    def test_process_request_returns_error_on_exception(self):
        mock_client = MagicMock()
        mock_client.messages.create.side_effect = TimeoutError("Timeout")
        mock_fs = MagicMock()
        mock_st = MagicMock()

        from src.agents.main_agent import MainAgent

        agent = MainAgent(client=mock_client, firestore_agent=mock_fs, storage_agent=mock_st)
        result = agent.process_request("Qualquer coisa.")

        assert result["success"] is False
        assert "Timeout" in result["error"]

    def test_process_request_truncated_when_ceiling_hit(self):
        """When the iteration ceiling is reached the response is marked truncated."""
        from src.agents.main_agent import MainAgent, MAX_ORCHESTRATOR_ITERATIONS

        mock_client = MagicMock()
        mock_fs = MagicMock()
        mock_st = MagicMock()

        mock_fs.process_query.return_value = {"success": True, "result": "ok"}

        # Every response is tool_use so the loop always wants another iteration.
        tool_resp = _make_response(
            [_tool_use_block("tu-99", "delegate_to_firestore_agent", {"task": "list"})],
            stop_reason="tool_use",
        )
        mock_client.messages.create.return_value = tool_resp

        agent = MainAgent(client=mock_client, firestore_agent=mock_fs, storage_agent=mock_st)
        result = agent.process_request("Loop forever")

        assert result["success"] is True
        assert result["truncated"] is True
        assert result["iterations"] == MAX_ORCHESTRATOR_ITERATIONS


class TestFirestoreSubagentTruncated:
    def test_handle_response_truncated_flag(self):
        """FirestoreSubagent marks result truncated when ceiling is hit."""
        from src.agents.firestore_subagent import FirestoreSubagent, MAX_TOOL_ITERATIONS

        mock_client = MagicMock()
        mock_service = MagicMock()
        mock_service.list_collections.return_value = []

        # Always return tool_use so the ceiling is hit.
        tool_resp = _make_response(
            [_tool_use_block("tu-fs", "list_collections", {})],
            stop_reason="tool_use",
        )
        mock_client.messages.create.return_value = tool_resp

        agent = FirestoreSubagent(client=mock_client, service=mock_service)
        result = agent.process_query("list forever")

        assert result["success"] is True
        assert result["truncated"] is True


class TestStorageSubagentTruncated:
    def test_handle_response_truncated_flag(self):
        """StorageSubagent marks result truncated when ceiling is hit."""
        from src.agents.storage_subagent import StorageSubagent, MAX_TOOL_ITERATIONS

        mock_client = MagicMock()
        mock_service = MagicMock()
        mock_service.list_files.return_value = []

        tool_resp = _make_response(
            [_tool_use_block("tu-st", "list_files", {})],
            stop_reason="tool_use",
        )
        mock_client.messages.create.return_value = tool_resp

        agent = StorageSubagent(client=mock_client, service=mock_service)
        result = agent.process_query("list forever")

        assert result["success"] is True
        assert result["truncated"] is True
