"""Firestore sub-agent.

:class:`FirestoreSubagent` wraps Claude tool-use to perform CRUD and query
operations against *any* Firestore collection.  It delegates actual database
calls to :class:`~src.services.firestore_service.FirestoreService`.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

from anthropic import Anthropic

from src.config.claude import MODEL, MAX_TOKENS, TEMPERATURE
from src.services.firestore_service import FirestoreService
from src.tools.firestore_tools import FIRESTORE_TOOLS

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """Você é um especialista em banco de dados Firestore.

Responsabilidades:
1. Consultar documentos em qualquer coleção usando filtros flexíveis.
2. Criar, atualizar e deletar documentos com validação dos dados.
3. Listar coleções disponíveis no banco de dados.
4. Fornecer insights claros sobre os resultados.

Diretrizes:
- Sempre valide parâmetros antes de executar operações de escrita.
- Ao criar documentos sem ID explícito, deixe o campo document_id vazio (será gerado automaticamente).
- Se uma operação falhar, explique o motivo de forma clara e objetiva.
- Limite consultas a 50 documentos por padrão para evitar sobrecarregar o sistema.
"""

MAX_TOOL_ITERATIONS = 10


class FirestoreSubagent:
    """Claude-powered sub-agent that executes Firestore operations via tool-use.

    Parameters
    ----------
    client:
        Anthropic client instance.  Injected in tests to avoid real API calls.
    service:
        :class:`~src.services.firestore_service.FirestoreService` instance.
        Injected in tests to avoid real Firestore calls.
    """

    def __init__(
        self,
        client: Optional[Anthropic] = None,
        service: Optional[FirestoreService] = None,
    ) -> None:
        from src.config.claude import client as default_client

        self._client: Anthropic = client or default_client
        self._service: FirestoreService = service or FirestoreService()

    # ------------------------------------------------------------------
    # Public
    # ------------------------------------------------------------------

    def process_query(self, user_query: str) -> Dict[str, Any]:
        """Process a natural-language Firestore query.

        Parameters
        ----------
        user_query:
            Free-text instruction such as
            "List all users whose status is 'active'".

        Returns
        -------
        dict
            ``{"success": bool, "result": str, "stop_reason": str}``
            or ``{"success": False, "error": str}`` on failure.
        """
        messages: List[Dict[str, Any]] = [{"role": "user", "content": user_query}]

        try:
            response = self._client.messages.create(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                temperature=TEMPERATURE,
                system=_SYSTEM_PROMPT,
                tools=FIRESTORE_TOOLS,
                messages=messages,
            )
            return self._handle_response(response, messages)
        except Exception as exc:
            logger.exception("FirestoreSubagent: unexpected error")
            return {"success": False, "error": str(exc)}

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _handle_response(self, response: Any, messages: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Drive the tool-use loop until the model stops requesting tools."""
        iterations = 0
        while response.stop_reason == "tool_use" and iterations < MAX_TOOL_ITERATIONS:
            iterations += 1
            tool_calls = [b for b in response.content if b.type == "tool_use"]
            tool_results: List[Dict[str, Any]] = []

            for call in tool_calls:
                result = self._execute_tool(call.name, call.input)
                tool_results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": call.id,
                        "content": json.dumps(result, default=str),
                    }
                )

            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user", "content": tool_results})

            response = self._client.messages.create(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                temperature=TEMPERATURE,
                system=_SYSTEM_PROMPT,
                tools=FIRESTORE_TOOLS,
                messages=messages,
            )

        truncated = response.stop_reason == "tool_use"  # loop ended by ceiling, not by end_turn
        if truncated:
            logger.warning(
                "FirestoreSubagent tool-use loop hit its ceiling of %d iterations. "
                "The result may be incomplete.",
                MAX_TOOL_ITERATIONS,
            )
        final_text = "".join(b.text for b in response.content if hasattr(b, "text"))
        return {
            "success": True,
            "result": final_text,
            "stop_reason": response.stop_reason,
            "truncated": truncated,
        }

    def _execute_tool(self, tool_name: str, tool_input: Dict[str, Any]) -> Dict[str, Any]:
        """Dispatch a tool call to the appropriate service method."""
        try:
            if tool_name == "query_documents":
                return self._query_documents(tool_input)
            if tool_name == "get_document":
                return self._get_document(tool_input)
            if tool_name == "create_document":
                return self._create_document(tool_input)
            if tool_name == "update_document":
                return self._update_document(tool_input)
            if tool_name == "delete_document":
                return self._delete_document(tool_input)
            if tool_name == "list_collections":
                return self._list_collections()
            return {"error": f"Unknown tool: {tool_name}"}
        except Exception as exc:
            logger.exception("Tool '%s' raised an exception", tool_name)
            return {"error": str(exc)}

    # ------------------------------------------------------------------
    # Tool implementations
    # ------------------------------------------------------------------

    def _query_documents(self, params: Dict[str, Any]) -> Dict[str, Any]:
        collection = params["collection"]
        results = self._service.query_documents(
            collection=collection,
            field=params.get("field"),
            operator=params.get("operator", "=="),
            value=params.get("value"),
            limit=int(params.get("limit", 20)),
        )
        return {"success": True, "collection": collection, "count": len(results), "data": results}

    def _get_document(self, params: Dict[str, Any]) -> Dict[str, Any]:
        doc = self._service.get_document(params["collection"], params["document_id"])
        if doc is None:
            return {
                "success": False,
                "error": f"Document '{params['document_id']}' not found in '{params['collection']}'",
            }
        return {"success": True, "data": doc}

    def _create_document(self, params: Dict[str, Any]) -> Dict[str, Any]:
        doc = self._service.create_document(
            collection=params["collection"],
            data=params["data"],
            document_id=params.get("document_id") or None,
        )
        return {"success": True, "document_id": doc["id"], "data": doc}

    def _update_document(self, params: Dict[str, Any]) -> Dict[str, Any]:
        doc = self._service.update_document(
            collection=params["collection"],
            document_id=params["document_id"],
            data=params["data"],
        )
        return {"success": True, "document_id": params["document_id"], "data": doc}

    def _delete_document(self, params: Dict[str, Any]) -> Dict[str, Any]:
        self._service.delete_document(params["collection"], params["document_id"])
        return {
            "success": True,
            "message": f"Document '{params['document_id']}' deleted from '{params['collection']}'",
        }

    def _list_collections(self) -> Dict[str, Any]:
        collections = self._service.list_collections()
        return {"success": True, "collections": collections}


__all__ = ["FirestoreSubagent"]
