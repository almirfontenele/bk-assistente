"""Storage sub-agent.

:class:`StorageSubagent` wraps Claude tool-use to perform file operations
against Google Cloud Storage via :class:`~src.services.storage_service.StorageService`.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

from anthropic import Anthropic

from src.config.claude import MODEL, MAX_TOKENS, TEMPERATURE
from src.services.storage_service import StorageService
from src.tools.storage_tools import STORAGE_TOOLS

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """Você é um especialista em gerenciamento de arquivos no Cloud Storage.

Responsabilidades:
1. Listar e filtrar arquivos por prefixo de caminho.
2. Obter metadados detalhados de arquivos específicos.
3. Gerar URLs assinadas para download seguro e temporário.
4. Copiar arquivos dentro do bucket.
5. Deletar arquivos desnecessários.

Diretrizes:
- Ao gerar URLs assinadas, confirme o tempo de expiração para o usuário.
- Ao deletar arquivos, peça confirmação se não estiver explícita na instrução.
- Se uma operação falhar (arquivo não encontrado, permissão negada), explique claramente.
- Prefixos de caminho terminam com '/' (ex: 'uploads/', 'reports/2024/').
"""

MAX_TOOL_ITERATIONS = 10


class StorageSubagent:
    """Claude-powered sub-agent for Cloud Storage operations.

    Parameters
    ----------
    client:
        Anthropic client.  Injected in tests.
    service:
        :class:`~src.services.storage_service.StorageService` instance.
        Injected in tests.
    """

    def __init__(
        self,
        client: Optional[Anthropic] = None,
        service: Optional[StorageService] = None,
    ) -> None:
        from src.config.claude import client as default_client

        self._client: Anthropic = client or default_client
        self._service: StorageService = service or StorageService()

    # ------------------------------------------------------------------
    # Public
    # ------------------------------------------------------------------

    def process_query(self, user_query: str) -> Dict[str, Any]:
        """Process a natural-language Storage query.

        Parameters
        ----------
        user_query:
            Free-text instruction such as "List all files in the 'uploads/' folder".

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
                tools=STORAGE_TOOLS,
                messages=messages,
            )
            return self._handle_response(response, messages)
        except Exception as exc:
            logger.exception("StorageSubagent: unexpected error")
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
                tools=STORAGE_TOOLS,
                messages=messages,
            )

        truncated = response.stop_reason == "tool_use"  # loop ended by ceiling, not by end_turn
        if truncated:
            logger.warning(
                "StorageSubagent tool-use loop hit its ceiling of %d iterations. "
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
            if tool_name == "list_files":
                return self._list_files(tool_input)
            if tool_name == "get_file_metadata":
                return self._get_file_metadata(tool_input)
            if tool_name == "get_signed_url":
                return self._get_signed_url(tool_input)
            if tool_name == "delete_file":
                return self._delete_file(tool_input)
            if tool_name == "copy_file":
                return self._copy_file(tool_input)
            return {"error": f"Unknown tool: {tool_name}"}
        except Exception as exc:
            logger.exception("Tool '%s' raised an exception", tool_name)
            return {"error": str(exc)}

    # ------------------------------------------------------------------
    # Tool implementations
    # ------------------------------------------------------------------

    def _list_files(self, params: Dict[str, Any]) -> Dict[str, Any]:
        files = self._service.list_files(
            prefix=params.get("prefix", ""),
            limit=int(params.get("limit", 50)),
        )
        return {"success": True, "count": len(files), "files": files}

    def _get_file_metadata(self, params: Dict[str, Any]) -> Dict[str, Any]:
        metadata = self._service.get_file_metadata(params["filename"])
        return {"success": True, "metadata": metadata}

    def _get_signed_url(self, params: Dict[str, Any]) -> Dict[str, Any]:
        url = self._service.get_signed_url(
            filename=params["filename"],
            expiration_hours=int(params.get("expiration_hours", 1)),
        )
        return {
            "success": True,
            "url": url,
            "expires_in_hours": int(params.get("expiration_hours", 1)),
        }

    def _delete_file(self, params: Dict[str, Any]) -> Dict[str, Any]:
        self._service.delete_file(params["filename"])
        return {"success": True, "message": f"File '{params['filename']}' deleted successfully."}

    def _copy_file(self, params: Dict[str, Any]) -> Dict[str, Any]:
        result = self._service.copy_file(params["source"], params["destination"])
        return {
            "success": True,
            "message": f"Copied '{params['source']}' to '{params['destination']}'",
            "metadata": result,
        }


__all__ = ["StorageSubagent"]
