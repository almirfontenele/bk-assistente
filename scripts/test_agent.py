"""Interactive CLI script to exercise the MainAgent end-to-end.

Run from the project root:

    # Local emulators
    FIRESTORE_EMULATOR_HOST=localhost:8080 \\
    GCLOUD_STORAGE_EMULATOR_HOST=http://localhost:9199 \\
    ANTHROPIC_API_KEY=sk-ant-... \\
    python scripts/test_agent.py

    # Specific query only
    python scripts/test_agent.py --query "Liste todos os usuários"

    # Skip a subset of built-in queries
    python scripts/test_agent.py --skip-index 2,3
"""

from __future__ import annotations

import argparse
import logging
import os
import sys

# Ensure the project root is on sys.path when running this file directly.
_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _root not in sys.path:
    sys.path.insert(0, _root)

# Load env files before importing src modules.
from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(_root, ".env.local"), override=False)
load_dotenv(os.path.join(_root, ".env"), override=False)

logging.basicConfig(level=os.getenv("LOG_LEVEL", "WARNING").upper())

from src.agents.main_agent import MainAgent  # noqa: E402

_SEPARATOR = "=" * 70

_DEFAULT_QUERIES = [
    "Crie um novo usuário chamado João Silva com email joao@example.com e role 'developer'.",
    "Liste todos os usuários cadastrados no banco de dados.",
    "Quais são os arquivos disponíveis no Cloud Storage?",
    "Gere uma URL de download válida por 2 horas para o arquivo 'report.pdf'.",
    "Crie um usuário chamado Maria Souza e depois liste os arquivos no diretório 'uploads/'.",
    "Quais coleções existem no banco de dados Firestore?",
]


def _run_query(agent: MainAgent, index: int, query: str) -> None:
    """Execute a single query and print formatted output."""
    print(f"\n{_SEPARATOR}")
    print(f"Query [{index}]: {query}")
    print(_SEPARATOR)

    result = agent.process_request(query)

    status = "OK" if result.get("success") else "FAIL"
    print(f"Status     : {status}")
    print(f"Iterations : {result.get('iterations', 0)}")

    if result.get("error"):
        print(f"Error      : {result['error']}")
    else:
        print(f"\nResponse:\n{result.get('response', '')}")


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="End-to-end CLI test for the bk-assistente MainAgent."
    )
    parser.add_argument(
        "--query",
        metavar="TEXT",
        help="Run a single custom query instead of the built-in suite.",
    )
    parser.add_argument(
        "--skip-index",
        metavar="N[,N...]",
        dest="skip_index",
        help="Comma-separated 0-based indexes of built-in queries to skip.",
        default="",
    )
    return parser.parse_args()


def main() -> int:
    """Entry point.  Returns exit code (0 = all succeeded, 1 = any failure)."""
    args = _parse_args()
    agent = MainAgent()

    if args.query:
        # Single custom query mode
        _run_query(agent, 0, args.query)
        return 0

    skip_set: set[int] = set()
    if args.skip_index:
        skip_set = {int(i.strip()) for i in args.skip_index.split(",") if i.strip()}

    any_failure = False
    for idx, query in enumerate(_DEFAULT_QUERIES):
        if idx in skip_set:
            print(f"\n[Skipping query {idx}]")
            continue
        _run_query(agent, idx, query)

    print(f"\n{_SEPARATOR}")
    print("All queries completed." if not any_failure else "Some queries failed.")
    return 1 if any_failure else 0


if __name__ == "__main__":
    sys.exit(main())
