"""Gemini client configuration.

Reads configuration from environment variables and exposes model-level
constants.  The Gemini client is created lazily via :func:`get_client` so
that importing this module does **not** construct a live HTTP client — this
avoids forcing test suites to pre-populate ``GEMINI_API_KEY`` before any
import.

:class:`GeminiClient` adapts the ``google-genai`` SDK to the same
``client.messages.create(...)`` surface the sub-agents previously used with
the Anthropic SDK, so the tool-use loops in the agent classes did not need to
be rewritten — only the client/model wiring changed.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Dict, List, Optional

from google import genai
from google.genai import types

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Model settings
# ---------------------------------------------------------------------------

MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
TEMPERATURE: float = float(os.getenv("GEMINI_TEMPERATURE", "0.7"))
MAX_TOKENS: int = int(os.getenv("GEMINI_MAX_TOKENS", "4096"))

# ---------------------------------------------------------------------------
# System prompt used by the main orchestrating agent
# ---------------------------------------------------------------------------

SYSTEM_PROMPT: str = """Você é um assistente inteligente especializado em gerenciar dados e arquivos.

Você tem acesso a ferramentas para:
1. Consultar e manipular dados no Firestore (banco de dados) em qualquer coleção.
2. Gerenciar arquivos no Cloud Storage (listar, baixar, copiar, deletar).

Diretrizes:
- Forneça respostas claras e estruturadas.
- Quando uma operação for concluída com sucesso, confirme o resultado com detalhes.
- Em caso de erro, explique o problema de forma clara e sugira alternativas quando possível.
- Em ambientes locais são usados emuladores; em produção são usados serviços reais do GCP.
  Esse detalhe é transparente para você – não precisa se preocupar com a configuração.
"""


# ---------------------------------------------------------------------------
# Anthropic -> Gemini schema/message adapters
# ---------------------------------------------------------------------------


def _to_gemini_schema(schema: Any) -> Any:
    """Strip JSON-Schema keywords the Gemini schema validator rejects (e.g. ``default``)."""
    if not isinstance(schema, dict):
        return schema
    cleaned = {k: v for k, v in schema.items() if k != "default"}
    if "properties" in cleaned:
        cleaned["properties"] = {k: _to_gemini_schema(v) for k, v in cleaned["properties"].items()}
    return cleaned


def _tools_to_gemini(tools: Optional[List[Dict[str, Any]]]) -> Optional[List[types.Tool]]:
    if not tools:
        return None
    declarations = [
        types.FunctionDeclaration(
            name=tool["name"],
            description=tool.get("description", ""),
            parameters=_to_gemini_schema(tool["input_schema"]),
        )
        for tool in tools
    ]
    return [types.Tool(function_declarations=declarations)]


def _block_get(block: Any, key: str) -> Any:
    return block.get(key) if isinstance(block, dict) else getattr(block, key, None)


def _find_call_name(messages: List[Dict[str, Any]], msg_index: int, tool_use_id: str) -> str:
    """Resolve a ``tool_use_id`` to its function name via the preceding assistant message."""
    for block in messages[msg_index - 1]["content"]:
        if _block_get(block, "type") == "tool_use" and _block_get(block, "id") == tool_use_id:
            return _block_get(block, "name")
    raise KeyError(f"Could not resolve function name for tool_use_id={tool_use_id!r}")


def _messages_to_contents(messages: List[Dict[str, Any]]) -> List[types.Content]:
    contents: List[types.Content] = []
    for index, message in enumerate(messages):
        role = "model" if message["role"] == "assistant" else "user"
        raw_content = message["content"]

        if isinstance(raw_content, str):
            contents.append(types.Content(role=role, parts=[types.Part(text=raw_content)]))
            continue

        parts: List[types.Part] = []
        for block in raw_content:
            block_type = _block_get(block, "type")
            if block_type == "text":
                parts.append(types.Part(text=_block_get(block, "text")))
            elif block_type == "tool_use":
                parts.append(
                    types.Part(
                        function_call=types.FunctionCall(
                            name=_block_get(block, "name"),
                            args=_block_get(block, "input"),
                        )
                    )
                )
            elif block_type == "tool_result":
                tool_use_id = block["tool_use_id"]
                name = _find_call_name(messages, index, tool_use_id)
                raw = block["content"]
                payload = json.loads(raw) if isinstance(raw, str) else raw
                parts.append(
                    types.Part(function_response=types.FunctionResponse(name=name, response={"result": payload}))
                )
        contents.append(types.Content(role=role, parts=parts))
    return contents


@dataclass
class _TextBlock:
    type: str
    text: str


@dataclass
class _ToolUseBlock:
    type: str
    id: str
    name: str
    input: Dict[str, Any]


class _GeminiResponse:
    """Adapts a Gemini ``GenerateContentResponse`` to the subset of the Anthropic
    ``Message`` interface consumed by the sub-agents' tool-use loops."""

    def __init__(self, raw: Any, call_index: int) -> None:
        content: List[Any] = []
        stop_reason = "end_turn"
        candidate = raw.candidates[0] if raw.candidates else None
        parts = candidate.content.parts if candidate is not None and candidate.content else []
        for i, part in enumerate(parts):
            if getattr(part, "function_call", None) is not None:
                stop_reason = "tool_use"
                content.append(
                    _ToolUseBlock(
                        type="tool_use",
                        id=f"call_{call_index}_{i}",
                        name=part.function_call.name,
                        input=dict(part.function_call.args or {}),
                    )
                )
            elif getattr(part, "text", None):
                content.append(_TextBlock(type="text", text=part.text))
        self.content = content
        self.stop_reason = stop_reason


class _GeminiMessages:
    def __init__(self, raw_client: "genai.Client") -> None:
        self._raw_client = raw_client
        self._call_count = 0

    def create(
        self,
        *,
        model: str,
        max_tokens: int,
        temperature: float,
        system: str,
        tools: Optional[List[Dict[str, Any]]] = None,
        messages: List[Dict[str, Any]],
    ) -> _GeminiResponse:
        contents = _messages_to_contents(messages)
        config = types.GenerateContentConfig(
            system_instruction=system,
            tools=_tools_to_gemini(tools),
            temperature=temperature,
            max_output_tokens=max_tokens,
        )
        raw = self._raw_client.models.generate_content(model=model, contents=contents, config=config)
        self._call_count += 1
        return _GeminiResponse(raw, self._call_count)


class GeminiClient:
    """Drop-in replacement for :class:`anthropic.Anthropic` used by the agents.

    Exposes ``client.messages.create(...)`` so the existing tool-use loops did
    not need to change beyond swapping the import.
    """

    def __init__(self, raw_client: "genai.Client") -> None:
        self.messages = _GeminiMessages(raw_client)


# ---------------------------------------------------------------------------
# Client factory – cached, created on first call, never at import time
# ---------------------------------------------------------------------------


@lru_cache(maxsize=1)
def get_client() -> GeminiClient:
    """Return a cached :class:`GeminiClient` instance.

    The underlying ``genai.Client`` is constructed the first time this
    function is called, **not** at module-import time.  This prevents side
    effects during test collection.
    """
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        logger.warning(
            "GEMINI_API_KEY is not set. The Gemini client will raise an "
            "authentication error on the first API call."
        )
    return GeminiClient(genai.Client(api_key=api_key))


# ---------------------------------------------------------------------------
# Backwards-compatible module-level ``client`` attribute
# ---------------------------------------------------------------------------
# Agents import ``from src.config.gemini import client``.  We keep that name
# working by making it a lazy proxy – the actual object is obtained from
# get_client() only when an attribute is first accessed.


class _LazyClient:
    """Thin proxy that forwards all attribute access to the real Gemini client."""

    def __getattr__(self, name: str):  # type: ignore[override]
        return getattr(get_client(), name)


client: GeminiClient = _LazyClient()  # type: ignore[assignment]

__all__ = ["client", "get_client", "GeminiClient", "MODEL", "TEMPERATURE", "MAX_TOKENS", "SYSTEM_PROMPT"]
