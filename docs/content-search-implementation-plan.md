# Plano de implementação: pesquisa de conteúdo de arquivos

> Baseado em [content-search-spec.md](./content-search-spec.md), ajustado à arquitetura atual do código (FastAPI + Gemini via `google-genai` + Firestore via `firebase_admin` + Cloud Storage via `StorageService`).

## Fase 1 — Extração de texto

**Novo arquivo:** `src/services/content_extractors.py`

- Função `extract_text(filename: str, content: bytes, content_type: str) -> str | None`, com dispatch por extensão:
  - `.txt`, `.md`, `.csv`: decode direto (utf-8, fallback latin-1)
  - `.pdf`: via `pypdf` (`PdfReader`, concatenando `page.extract_text()`)
  - `.docx`: via `python-docx` (`Document`, concatenando parágrafos)
- Retorna `None` (não levanta exceção) quando o tipo não é suportado ou a extração falha — RNF-03 exige que falhas de extração não bloqueiem o upload.
- **Novas dependências em `requirements.txt`:** `pypdf`, `python-docx`.

## Fase 2 — Índice no Firestore

**Novo arquivo:** `src/services/content_search_service.py`

- Coleção `file_content_index`. Reaproveita o client via `src.config.firestore.get_firestore_client()`, mas com métodos próprios — `FirestoreService.query_documents` só suporta filtro de igualdade em um único campo, insuficiente para busca com múltiplos termos.
- ID do documento = `file_id` sanitizado (mesma função `_sanitise_filename` de `routes/files.py`), garantindo relação 1:1 com o arquivo e simplificando update/delete.
- Tokenização básica: lowercase + remoção de acentos (`unicodedata.normalize('NFKD', ...)`) + split por regex `\w+`, gerando `tokens: List[str]` (usado com `array_contains_any`). Mantém também `chunks` (texto original dividido em blocos de ~300 caracteres com `start_char`/`end_char`) para montar o excerpt do resultado.
- Métodos:
  - `index_file(file_id, filename, content_type, text)`: tokeniza e grava/atualiza o documento com `status="indexed"`; se `text` vier vazio/`None`, grava `status="failed"`.
  - `remove_index(file_id)`: remove o documento do índice.
  - `search(query: str, limit: int) -> list[dict]`: tokeniza a query, usa `array_contains_any` (limite de 10 valores do Firestore — truncar termos se necessário) para pré-filtrar candidatos, depois faz scoring client-side simples (proporção de tokens da query presentes no documento) e ordena por score. O excerpt é extraído do chunk com maior número de matches.

## Fase 3 — Ganchos no fluxo de upload/remoção

**Editar:** `src/routes/files.py`

- Em `POST /upload`, após `upload_file` ter sucesso: chamar `extract_text` e `content_search_service.index_file(...)` dentro de um `try/except` isolado da resposta HTTP — logar falha (RNF-04) sem propagar erro (RNF-03, RF-01).
- Em `DELETE /{filename:path}`, após `delete_file`: chamar `content_search_service.remove_index(file_id)` (RF-06), também em `try/except` para não quebrar a remoção do blob caso o índice já não exista.

## Fase 4 — Endpoints REST

**Editar:** `src/routes/files.py`

- `GET /api/files/search?q=...&limit=10`: chama `content_search_service.search`, retorna `SearchResultsResponse` (Pydantic: `count: int`, `results: list[SearchResultItem]` com `filename`, `path`, `content_type`, `score`, `excerpt`, `indexed_at`). Protegido por `Depends(require_auth)` (RNF-01).
- `POST /api/files/{filename:path}/reindex`: busca o blob via `StorageService`, baixa o conteúdo, roda `extract_text` + `index_file` (RF-05), retorna status da reindexação.
- Erros seguindo o padrão já usado nas rotas: `FileNotFoundError` → 404, `ValueError` → 400, exceção genérica → 500 com `logger.exception`.

## Fase 5 — Tool do agente

**Editar:** `src/tools/storage_tools.py`

- Adicionar a `STORAGE_TOOLS` o schema `search_file_content`: `{name, description, input_schema: {query: string, limit: integer opcional}}`, no mesmo formato Anthropic-style dos demais tools.

**Editar:** `src/agents/storage_subagent.py`

- Adicionar branch em `_execute_tool` para `search_file_content`, chamando um novo método `_search_content(params)` que usa `content_search_service.search` e retorna `{"success": True, "results": [...]}` ou `{"error": ...}`.
- Atualizar `_SYSTEM_PROMPT` do `StorageSubagent` mencionando a nova capacidade (RF-07), já que esse subagente já concentra a lógica de arquivos.

## Fase 6 — Testes

- `tests/test_services_content_search.py` (novo): extração de texto por tipo, tokenização/normalização (acentos, maiúsculas/minúsculas), indexação, remoção e scoring/ranking da busca — com Firestore mockado, sem depender de emulador real.
- `tests/test_routes.py`: casos para `GET /search` (200 com resultados, 200 vazio, 401 sem auth) e `POST /reindex` (200, 404 para arquivo inexistente).
- `tests/test_agent_tools.py`: schema do novo tool + dispatch do serviço mockado.
- `tests/test_agents.py`: loop de tool-use do `StorageSubagent` cobrindo `search_file_content`.

## Ordem de execução recomendada

1. `content_extractors.py` + dependências (`pypdf`, `python-docx`) + testes unitários de extração.
2. `content_search_service.py` (index/remove/search) + testes com Firestore mockado.
3. Ganchos de upload/delete em `routes/files.py` (indexação automática, RF-01/RF-06).
4. Endpoints `GET /search` e `POST /reindex` + testes de rota.
5. Tool `search_file_content` + dispatch no `StorageSubagent` + testes de agente.
6. Validação manual: upload de `.txt`/`.pdf`, busca via REST e via pergunta ao agente, reindexação, remoção.

## Riscos a monitorar durante a implementação

- Limite de 10 valores em `array_contains_any` do Firestore — truncar termos de busca longos.
- Tamanho máximo de documento no Firestore (1 MiB): evitar persistir o texto completo do arquivo, armazenando apenas chunks curtos e `text_length`.
