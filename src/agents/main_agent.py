"""Main orchestrating agent.

:class:`MainAgent` receives free-text requests from callers and delegates work
to :class:`~src.agents.firestore_subagent.FirestoreSubagent` and/or
:class:`~src.agents.storage_subagent.StorageSubagent` via Claude tool-use.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

from anthropic import Anthropic

from src.config.claude import MODEL, MAX_TOKENS, TEMPERATURE, SYSTEM_PROMPT
from src.agents.firestore_subagent import FirestoreSubagent
from src.agents.storage_subagent import StorageSubagent

logger = logging.getLogger(__name__)

_ORCHESTRATOR_PROMPT = SYSTEM_PROMPT + """
Você pode delegar tarefas a dois especialistas:

1. **delegate_to_firestore_agent** – Para qualquer operação de banco de dados:
   - Consultar, criar, atualizar e deletar documentos em qualquer coleção.
   - Filtrar, listar coleções e fazer queries avançadas.

2. **delegate_to_storage_agent** – Para qualquer operação com arquivos:
   - Listar, obter metadados, gerar URLs de download, copiar ou deletar arquivos.

Para cada requisição:
1. Analise se envolve dados (Firestore), arquivos (Storage), ou ambos.
2. Delegue ao(s) agente(s) apropriado(s) com instruções claras.
3. Agrege os resultados e apresente de forma coesa e útil ao usuário.

Se a tarefa envolver ambos os sistemas, coordene as delegações e combine os resultados.
"""

_DELEGATION_TOOLS: List[Dict[str, Any]] = [
    {
        "name": "delegate_to_firestore_agent",
        "description": (
            "Delegate a database task to the Firestore sub-agent. "
            "Use for any operation involving reading or writing data in Firestore collections."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "task": {
                    "type": "string",
                    "description": "Clear, detailed description of the task to perform in Firestore.",
                }
            },
            "required": ["task"],
        },
    },
    {
        "name": "delegate_to_storage_agent",
        "description": (
            "Delegate a file management task to the Storage sub-agent. "
            "Use for any operation involving files in Cloud Storage."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "task": {
                    "type": "string",
                    "description": "Clear, detailed description of the file operation to perform.",
                }
            },
            "required": ["task"],
        },
    },
]

MAX_ORCHESTRATOR_ITERATIONS = 8


class MainAgent:
    """Orchestrating agent that coordinates Firestore and Storage sub-agents.

    Parameters
    ----------
    client:
        Anthropic client.  Injected in tests.
    firestore_agent:
        :class:`FirestoreSubagent` instance.  Injected in tests.
    storage_agent:
        :class:`StorageSubagent` instance.  Injected in tests.
    """

    def __init__(
        self,
        client: Optional[Anthropic] = None,
        firestore_agent: Optional[FirestoreSubagent] = None,
        storage_agent: Optional[StorageSubagent] = None,
    ) -> None:
        from src.config.claude import client as default_client

        self._client: Anthropic = client or default_client
        self._firestore_agent: FirestoreSubagent = firestore_agent or FirestoreSubagent()
        self._storage_agent: StorageSubagent = storage_agent or StorageSubagent()

    # ------------------------------------------------------------------
    # Public
    # ------------------------------------------------------------------

    def process_request(self, user_request: str) -> Dict[str, Any]:
        """Process a user request by orchestrating sub-agents.

        Parameters
        ----------
        user_request:
            Free-text request from the end user.

        Returns
        -------
        dict
            ``{"success": bool, "response": str, "iterations": int}``
            or ``{"success": False, "error": str}`` on failure.
        """
        messages: List[Dict[str, Any]] = [{"role": "user", "content": user_request}]

        try:
            response = self._client.messages.create(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                temperature=TEMPERATURE,
                system=_ORCHESTRATOR_PROMPT,
                tools=_DELEGATION_TOOLS,
                messages=messages,
            )
            return self._handle_response(response, messages)
        except Exception as exc:
            logger.exception("MainAgent: unexpected error")
            return {"success": False, "error": str(exc)}

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _handle_response(self, response: Any, messages: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Drive the orchestration loop until the model stops delegating."""
        iterations = 0
        while response.stop_reason == "tool_use" and iterations < MAX_ORCHESTRATOR_ITERATIONS:
            iterations += 1
            tool_calls = [b for b in response.content if b.type == "tool_use"]
            tool_results: List[Dict[str, Any]] = []

            for call in tool_calls:
                result = self._delegate(call.name, call.input)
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
                system=_ORCHESTRATOR_PROMPT,
                tools=_DELEGATION_TOOLS,
                messages=messages,
            )

        truncated = response.stop_reason == "tool_use"  # loop ended by ceiling, not by end_turn
        if truncated:
            logger.warning(
                "MainAgent orchestration loop hit its ceiling of %d iterations. "
                "The response may be incomplete.",
                MAX_ORCHESTRATOR_ITERATIONS,
            )
        final_text = "".join(b.text for b in response.content if hasattr(b, "text"))
        return {
            "success": True,
            "response": final_text,
            "iterations": iterations,
            "truncated": truncated,
        }

    def _delegate(self, tool_name: str, tool_input: Dict[str, Any]) -> Dict[str, Any]:
        """Forward a delegation call to the appropriate sub-agent."""
        task: str = tool_input.get("task", "")

        if tool_name == "delegate_to_firestore_agent":
            logger.debug("Delegating to FirestoreSubagent: %s", task[:80])
            return self._firestore_agent.process_query(task)

        if tool_name == "delegate_to_storage_agent":
            logger.debug("Delegating to StorageSubagent: %s", task[:80])
            return self._storage_agent.process_query(task)

        logger.warning("Unknown delegation tool: %s", tool_name)
        return {"error": f"Unknown delegation tool: {tool_name}"}


__all__ = ["MainAgent"]
