# bk-assistente

Assistente de IA com backend em FastAPI que entende pedidos em linguagem natural e executa operações reais de dados: consultar/criar/atualizar/deletar documentos no **Firestore** e gerenciar arquivos no **Cloud Storage**, tudo orquestrado por um agente **Gemini** com tool-use (function calling).

## Para que serve

A API expõe um único endpoint conversacional (`POST /api/agent/query`) que recebe uma frase em português, por exemplo:

- "Liste todos os usuários com status ativo"
- "Crie um usuário chamado Ana com email ana@example.com"
- "Gere uma URL de download para o arquivo relatorio.pdf"

Por trás dele existe um agente orquestrador (`MainAgent`) que decide se o pedido envolve dados (Firestore), arquivos (Storage), ou ambos, e delega para o sub-agente especializado correspondente:

```
Cliente ──▶ MainAgent (Gemini) ──▶ FirestoreSubagent (Gemini) ──▶ Firestore
                               └─▶ StorageSubagent  (Gemini) ──▶ Cloud Storage
```

Cada sub-agente usa function calling do Gemini para chamar ferramentas tipadas (`query_documents`, `create_document`, `list_files`, `get_signed_url`, etc.), que por sua vez chamam os serviços reais (`FirestoreService`, `StorageService`).

Além do endpoint de agente, a API também expõe rotas REST diretas para arquivos e usuários (`/api/files`, `/api/users`) para quem preferir integrar sem passar pelo agente.

### Principais endpoints

| Rota | Descrição |
|---|---|
| `POST /api/agent/query` | Envia um pedido em linguagem natural ao agente orquestrador |
| `GET /api/agent/health` | Status do agente e dos sub-agentes |
| `GET /api/agent/capabilities` | Lista o que cada sub-agente sabe fazer |
| `GET /api/files`, `/api/users` | CRUD direto (sem passar pelo agente) |
| `GET /health` | Health check da aplicação |
| `GET /docs` | Documentação interativa (Swagger UI) |

## Requisitos

- Python 3.12+
- Uma **chave de API do Gemini** ([Google AI Studio](https://aistudio.google.com/apikey))
- Para rodar com emuladores locais (recomendado para desenvolvimento):
  - **Java 8+** (JRE) — necessário para o emulador do Firestore
    ```bash
    sudo apt-get install -y default-jre-headless
    ```
  - **gcloud CLI** ([instruções de instalação](https://cloud.google.com/sdk/docs/install)) com o componente do emulador:
    ```bash
    gcloud components install cloud-firestore-emulator
    ```
  - **Docker** — necessário para o emulador do Cloud Storage (`fake-gcs-server`)

## Como executar localmente

1. Copie o arquivo de ambiente de exemplo e preencha sua chave do Gemini:

   ```bash
   cp .env.local .env.local.bak 2>/dev/null  # se já existir e quiser um backup
   ```

   Edite `.env.local` e defina pelo menos:

   ```env
   GEMINI_API_KEY=sua-chave-aqui
   ```

   As demais variáveis já vêm com valores padrão sensatos para desenvolvimento local (emuladores do Firestore/Storage, projeto fictício `local-dev-project`, `BEARER_TOKEN=qualquer-valor`).

2. Rode o script de inicialização:

   ```bash
   ./start.sh
   ```

   O script, sem exigir nenhum passo manual:
   - cria o virtualenv em `.venv` (se ainda não existir) e instala as dependências de `requirements.txt`;
   - carrega as variáveis de `.env.local`;
   - sobe o **emulador do Firestore** (`gcloud emulators firestore start`) se `FIRESTORE_EMULATOR_HOST` estiver configurado e nada já estiver escutando ali;
   - sobe o **emulador do Storage** (`fake-gcs-server` via Docker) se `GCLOUD_STORAGE_EMULATOR_HOST` estiver configurado, e cria o bucket configurado em `GOOGLE_CLOUD_BUCKET`;
   - inicia a API com `uvicorn` em `http://localhost:3000` (com `--reload` se `APP_DEBUG=true`).

   Ao encerrar (`Ctrl+C`), o script derruba a API e os dois emuladores que ele mesmo subiu.

3. Teste que está tudo no ar:

   ```bash
   curl http://localhost:3000/health
   curl -H "Authorization: Bearer qualquer-valor" http://localhost:3000/api/agent/health
   ```

4. Faça um pedido ao agente:

   ```bash
   curl -X POST http://localhost:3000/api/agent/query \
     -H "Authorization: Bearer qualquer-valor" \
     -H "Content-Type: application/json" \
     -d '{"query": "Liste as coleções disponíveis no Firestore."}'
   ```

5. Explore a documentação interativa em [http://localhost:3000/docs](http://localhost:3000/docs).

### Autenticação

Todas as rotas (exceto `/health`) exigem um header `Authorization: Bearer <token>`. Em desenvolvimento local, o valor aceito é o configurado em `BEARER_TOKEN` no `.env.local` (`qualquer-valor` por padrão). Para desabilitar a checagem completamente, defina `AUTH_DISABLED=true`.

### Rodando os testes

```bash
source .venv/bin/activate
pytest
```

## Variáveis de ambiente

Veja `.env.local` para a lista completa e valores de exemplo. As mais relevantes:

| Variável | Descrição |
|---|---|
| `GEMINI_API_KEY` | Chave de API do Gemini (obrigatória) |
| `GEMINI_MODEL` | Modelo usado pelos agentes (padrão: `gemini-2.5-flash`) |
| `FIRESTORE_EMULATOR_HOST` | Endereço do emulador do Firestore (remova para usar Firestore real via ADC) |
| `GCLOUD_STORAGE_EMULATOR_HOST` | Endereço do emulador do Storage (remova para usar GCS real via ADC) |
| `GOOGLE_CLOUD_PROJECT` / `GOOGLE_CLOUD_BUCKET` | Projeto e bucket usados pelos serviços |
| `BEARER_TOKEN` / `AUTH_DISABLED` | Configuração de autenticação |
| `APP_HOST` / `APP_PORT` / `APP_DEBUG` | Configuração do servidor FastAPI |

## Deploy em produção (GCP)

O projeto inclui `Dockerfile`, `cloudbuild.yaml` e configuração Terraform em `infrastructure/` para rodar em Cloud Run com Firestore e Cloud Storage reais. Veja `GCP-MIGRATION-SUMMARY.md` e `docs/` para detalhes de infraestrutura.
