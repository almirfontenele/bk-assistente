"""Claude / Anthropic client configuration.

Reads configuration from environment variables and exposes model-level
constants.  The Anthropic client is created lazily via :func:`get_client`
so that importing this module does **not** construct a live HTTP client –
this avoids forcing test suites to pre-populate ``ANTHROPIC_API_KEY`` before
any import.
"""

from __future__ import annotations

import logging
import os
from functools import lru_cache

from anthropic import Anthropic

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Model settings
# ---------------------------------------------------------------------------

MODEL: str = os.getenv("CLAUDE_MODEL", "claude-3-5-sonnet-20241022")
TEMPERATURE: float = float(os.getenv("CLAUDE_TEMPERATURE", "0.7"))
MAX_TOKENS: int = int(os.getenv("CLAUDE_MAX_TOKENS", "4096"))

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
# Client factory – cached, created on first call, never at import time
# ---------------------------------------------------------------------------


@lru_cache(maxsize=1)
def get_client() -> Anthropic:
    """Return a cached :class:`Anthropic` client instance.

    The client is constructed the first time this function is called, **not**
    at module-import time.  This prevents side effects during test collection.
    """
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        logger.warning(
            "ANTHROPIC_API_KEY is not set. The Anthropic client will raise an "
            "AuthenticationError on the first API call."
        )
    return Anthropic(api_key=api_key)


# ---------------------------------------------------------------------------
# Backwards-compatible module-level ``client`` attribute
# ---------------------------------------------------------------------------
# Agents already import ``from src.config.claude import client``.  We keep
# that name working by making it a lazy proxy – the actual object is obtained
# from get_client() only when an attribute is first accessed.


class _LazyClient:
    """Thin proxy that forwards all attribute access to the real Anthropic client."""

    def __getattr__(self, name: str):  # type: ignore[override]
        return getattr(get_client(), name)


client: Anthropic = _LazyClient()  # type: ignore[assignment]

__all__ = ["client", "get_client", "MODEL", "TEMPERATURE", "MAX_TOKENS", "SYSTEM_PROMPT"]
