# Implementação de Agentes Claude ADK com Firestore e Cloud Storage

## Visão Geral

Este documento descreve a implementação de um **agente principal** que orquestra **subagentes especializados** para realizar operações em Firestore (banco de dados) e Cloud Storage (arquivos), com suporte a ambientes locais (emuladores) e produção (GCP).

### Arquitetura

```
┌─────────────────────────────────────────────────────────────┐
│          Aplicação FastAPI                                   │
└─────────────────────────────────────────────────────────────┘
                         ↓
┌─────────────────────────────────────────────────────────────┐
│          Agente Principal (Claude + Tools)                   │
│  - Processa requisições naturais                            │
│  - Orquestra subagentes                                     │
│  - Gerencia estado e contexto                               │
└─────────────────────────────────────────────────────────────┘
          ↙                              ↘
┌──────────────────────┐      ┌──────────────────────┐
│ Subagente Firestore  │      │ Subagente Storage    │
│ - Query              │      │ - Upload             │
│ - Create/Update/Del  │      │ - Download           │
│ - Busca avançada     │      │ - List/Delete        │
│ - Validações         │      │ - Metadados          │
└──────────────────────┘      └──────────────────────┘
          ↓                              ↓
┌──────────────────────┐      ┌──────────────────────┐
│ Firestore Emulator   │      │ Storage Emulator     │
│ ou Cloud Firestore   │      │ ou Cloud Storage     │
└──────────────────────┘      └──────────────────────┘
```

### Benefícios

- ✅ Interface natural em linguagem humana
- ✅ Separação de responsabilidades entre agentes
- ✅ Suporte a ambientes local e cloud transparente
- ✅ Escalabilidade para novos subagentes
- ✅ Auditoria e rastreamento de operações
- ✅ Tratamento robusto de erros

---

## Pré-requisitos

Além dos pré-requisitos do documento `LOCAL-FIRESTORE-EMULATOR-PYTHON.md`:

```bash
# Instalar SDK do Claude
pip install anthropic

# Ou adicionar ao requirements.txt
anthropic>=0.7.0
```

---

## Estrutura de Projeto

```
bk-assistente/
├── src/
│   ├── __init__.py
│   ├── main.py                          # FastAPI app
│   ├── config/
│   │   ├── __init__.py
│   │   ├── firestore.py
│   │   ├── storage.py
│   │   └── claude.py                    # ← Novo
│   ├── services/
│   │   ├── __init__.py
│   │   ├── firestore_service.py
│   │   └── storage_service.py
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── main_agent.py                # ← Novo: agente principal
│   │   ├── firestore_subagent.py        # ← Novo: subagente Firestore
│   │   └── storage_subagent.py          # ← Novo: subagente Storage
│   ├── tools/
│   │   ├── __init__.py
│   │   ├── firestore_tools.py           # ← Novo: definições de tools
│   │   └── storage_tools.py             # ← Novo: definições de tools
│   └── routes/
│       ├── __init__.py
│       ├── users.py
│       ├── files.py
│       └── agent.py                     # ← Novo: rotas de agente
├── tests/
│   ├── test_agents.py                   # ← Novo
│   └── test_agent_tools.py              # ← Novo
├── .env.local
├── requirements.txt
├── Dockerfile.dev
├── docker-compose.dev.yml
├── Makefile
└── README.md
```

---

## 1. Configuração Claude

**`src/config/claude.py`:**

```python
import os
from anthropic import Anthropic

# Inicializar cliente Anthropic
client = Anthropic(
    api_key=os.getenv("ANTHROPIC_API_KEY"),
)

# Configurações de modelo
MODEL = os.getenv("CLAUDE_MODEL", "claude-3-5-sonnet-20241022")
TEMPERATURE = float(os.getenv("CLAUDE_TEMPERATURE", "0.7"))
MAX_TOKENS = int(os.getenv("CLAUDE_MAX_TOKENS", "4096"))

# Contexto do agente
SYSTEM_PROMPT = """Você é um assistente inteligente especializado em gerenciar dados e arquivos.

Você tem acesso a ferramentas para:
1. Consultar e manipular dados no Firestore (banco de dados)
2. Gerenciar arquivos no Cloud Storage

Sempre forneça respostas claras e estruturadas. Quando uma operação for concluída com sucesso, 
confirme o resultado. Em caso de erro, explique o problema de forma clara.

Para ambientes locais, você usa emuladores. Para produção, você usa serviços reais do GCP.
A configuração é transparente - você não precisa se preocupar com isso.
"""

__all__ = ["client", "MODEL", "TEMPERATURE", "MAX_TOKENS", "SYSTEM_PROMPT"]
```

---

## 2. Definições de Tools - Firestore

**`src/tools/firestore_tools.py`:**

```python
"""
Definições de ferramentas (tools) para Firestore.
Estas ferramentas são usadas pelos agentes para interagir com Firestore.
"""

FIRESTORE_TOOLS = [
    {
        "name": "query_firestore",
        "description": "Consultar documentos na coleção Firestore com filtros opcionais",
        "input_schema": {
            "type": "object",
            "properties": {
                "collection": {
                    "type": "string",
                    "description": "Nome da coleção (ex: 'users', 'products')"
                },
                "field": {
                    "type": "string",
                    "description": "Campo para filtro (ex: 'name', 'status')"
                },
                "operator": {
                    "type": "string",
                    "enum": ["==", "<", ">", "<=", ">=", "!="],
                    "description": "Operador de comparação"
                },
                "value": {
                    "description": "Valor para comparação"
                },
                "limit": {
                    "type": "integer",
                    "default": 10,
                    "description": "Limite de resultados"
                }
            },
            "required": ["collection"]
        }
    },
    {
        "name": "get_document",
        "description": "Obter um documento específico pelo ID",
        "input_schema": {
            "type": "object",
            "properties": {
                "collection": {
                    "type": "string",
                    "description": "Nome da coleção"
                },
                "document_id": {
                    "type": "string",
                    "description": "ID do documento"
                }
            },
            "required": ["collection", "document_id"]
        }
    },
    {
        "name": "create_document",
        "description": "Criar novo documento",
        "input_schema": {
            "type": "object",
            "properties": {
                "collection": {
                    "type": "string",
                    "description": "Nome da coleção"
                },
                "document_id": {
                    "type": "string",
                    "description": "ID do documento (opcional, será gerado se não fornecido)"
                },
                "data": {
                    "type": "object",
                    "description": "Dados do documento"
                }
            },
            "required": ["collection", "data"]
        }
    },
    {
        "name": "update_document",
        "description": "Atualizar documento existente",
        "input_schema": {
            "type": "object",
            "properties": {
                "collection": {
                    "type": "string",
                    "description": "Nome da coleção"
                },
                "document_id": {
                    "type": "string",
                    "description": "ID do documento"
                },
                "data": {
                    "type": "object",
                    "description": "Dados para atualizar"
                }
            },
            "required": ["collection", "document_id", "data"]
        }
    },
    {
        "name": "delete_document",
        "description": "Deletar documento",
        "input_schema": {
            "type": "object",
            "properties": {
                "collection": {
                    "type": "string",
                    "description": "Nome da coleção"
                },
                "document_id": {
                    "type": "string",
                    "description": "ID do documento"
                }
            },
            "required": ["collection", "document_id"]
        }
    },
    {
        "name": "list_collections",
        "description": "Listar todas as coleções disponíveis",
        "input_schema": {
            "type": "object",
            "properties": {}
        }
    }
]

__all__ = ["FIRESTORE_TOOLS"]
```

---

## 3. Definições de Tools - Storage

**`src/tools/storage_tools.py`:**

```python
"""
Definições de ferramentas (tools) para Cloud Storage.
"""

STORAGE_TOOLS = [
    {
        "name": "list_files",
        "description": "Listar arquivos no Cloud Storage",
        "input_schema": {
            "type": "object",
            "properties": {
                "prefix": {
                    "type": "string",
                    "description": "Prefixo para filtrar arquivos (ex: 'uploads/', 'documents/2024')"
                },
                "limit": {
                    "type": "integer",
                    "default": 50,
                    "description": "Limite de resultados"
                }
            }
        }
    },
    {
        "name": "get_file_metadata",
        "description": "Obter metadados de um arquivo",
        "input_schema": {
            "type": "object",
            "properties": {
                "filename": {
                    "type": "string",
                    "description": "Nome do arquivo"
                }
            },
            "required": ["filename"]
        }
    },
    {
        "name": "get_signed_url",
        "description": "Gerar URL assinada para baixar arquivo",
        "input_schema": {
            "type": "object",
            "properties": {
                "filename": {
                    "type": "string",
                    "description": "Nome do arquivo"
                },
                "expiration_hours": {
                    "type": "integer",
                    "default": 1,
                    "description": "Horas até a URL expirar"
                }
            },
            "required": ["filename"]
        }
    },
    {
        "name": "delete_file",
        "description": "Deletar arquivo do Cloud Storage",
        "input_schema": {
            "type": "object",
            "properties": {
                "filename": {
                    "type": "string",
                    "description": "Nome do arquivo a deletar"
                }
            },
            "required": ["filename"]
        }
    },
    {
        "name": "copy_file",
        "description": "Copiar arquivo dentro do Cloud Storage",
        "input_schema": {
            "type": "object",
            "properties": {
                "source": {
                    "type": "string",
                    "description": "Arquivo de origem"
                },
                "destination": {
                    "type": "string",
                    "description": "Arquivo de destino"
                }
            },
            "required": ["source", "destination"]
        }
    }
]

__all__ = ["STORAGE_TOOLS"]
```

---

## 4. Subagente Firestore

**`src/agents/firestore_subagent.py`:**

```python
import json
from typing import Any, Dict
from src.config.claude import client, MODEL, TEMPERATURE, MAX_TOKENS
from src.services.firestore_service import FirestoreService
from src.tools.firestore_tools import FIRESTORE_TOOLS

class FirestoreSubagent:
    """Subagente especializado em operações Firestore"""

    def __init__(self):
        self.service = FirestoreService()
        self.tools = FIRESTORE_TOOLS
        self.system_prompt = """Você é um especialista em banco de dados Firestore.

Suas responsabilidades:
1. Consultar dados no Firestore
2. Criar, atualizar e deletar documentos
3. Executar queries avançadas com filtros
4. Fornecer insights sobre os dados

Sempre valide os dados antes de criar/atualizar documentos.
Se uma operação falhar, explique o motivo de forma clara."""

    def process_query(self, user_query: str) -> Dict[str, Any]:
        """Processar query do usuário usando agente"""
        try:
            messages = [
                {"role": "user", "content": user_query}
            ]

            response = client.messages.create(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                temperature=TEMPERATURE,
                system=self.system_prompt,
                tools=self.tools,
                messages=messages
            )

            # Processar resposta e tool calls
            return self._handle_response(response, messages)

        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "message": "Erro ao processar query Firestore"
            }

    def _handle_response(self, response, messages):
        """Processar resposta e executar tool calls"""
        while response.stop_reason == "tool_use":
            # Encontrar tool calls na resposta
            tool_calls = [
                block for block in response.content
                if block.type == "tool_use"
            ]

            # Executar cada tool call
            tool_results = []
            for tool_call in tool_calls:
                result = self._execute_tool(tool_call.name, tool_call.input)
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tool_call.id,
                    "content": json.dumps(result)
                })

            # Adicionar tool results à conversa
            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user", "content": tool_results})

            # Continuar conversa
            response = client.messages.create(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                temperature=TEMPERATURE,
                system=self.system_prompt,
                tools=self.tools,
                messages=messages
            )

        # Extrair texto final
        final_text = ""
        for block in response.content:
            if hasattr(block, "text"):
                final_text += block.text

        return {
            "success": True,
            "result": final_text,
            "stop_reason": response.stop_reason
        }

    def _execute_tool(self, tool_name: str, tool_input: Dict) -> Dict:
        """Executar tool específica"""
        try:
            if tool_name == "query_firestore":
                return self._query_firestore(tool_input)
            elif tool_name == "get_document":
                return self._get_document(tool_input)
            elif tool_name == "create_document":
                return self._create_document(tool_input)
            elif tool_name == "update_document":
                return self._update_document(tool_input)
            elif tool_name == "delete_document":
                return self._delete_document(tool_input)
            elif tool_name == "list_collections":
                return self._list_collections()
            else:
                return {"error": f"Tool desconhecida: {tool_name}"}
        except Exception as e:
            return {"error": str(e)}

    def _query_firestore(self, params: Dict) -> Dict:
        """Implementar query_firestore"""
        try:
            collection = params.get("collection")
            field = params.get("field")
            operator = params.get("operator", "==")
            value = params.get("value")
            limit = params.get("limit", 10)

            if field and value:
                results = self.service.query_users(field, operator, value)
            else:
                results = self.service.list_users(limit)

            return {
                "success": True,
                "count": len(results),
                "data": results[:limit]
            }
        except Exception as e:
            return {"error": str(e)}

    def _get_document(self, params: Dict) -> Dict:
        """Implementar get_document"""
        try:
            collection = params.get("collection")
            document_id = params.get("document_id")

            # Simplificado: apenas para users
            if collection == "users":
                result = self.service.get_user(document_id)
                return {
                    "success": True if result else False,
                    "data": result
                }
            else:
                return {"error": f"Collection '{collection}' não suportada"}
        except Exception as e:
            return {"error": str(e)}

    def _create_document(self, params: Dict) -> Dict:
        """Implementar create_document"""
        try:
            collection = params.get("collection")
            document_id = params.get("document_id", "auto")
            data = params.get("data", {})

            if collection == "users":
                if document_id == "auto":
                    # Gerar ID automático
                    import uuid
                    document_id = str(uuid.uuid4())
                
                result = self.service.create_user(document_id, data)
                return {"success": True, "document_id": document_id, "data": result}
            else:
                return {"error": f"Collection '{collection}' não suportada"}
        except Exception as e:
            return {"error": str(e)}

    def _update_document(self, params: Dict) -> Dict:
        """Implementar update_document"""
        try:
            collection = params.get("collection")
            document_id = params.get("document_id")
            data = params.get("data", {})

            if collection == "users":
                result = self.service.update_user(document_id, data)
                return {"success": True, "document_id": document_id, "data": result}
            else:
                return {"error": f"Collection '{collection}' não suportada"}
        except Exception as e:
            return {"error": str(e)}

    def _delete_document(self, params: Dict) -> Dict:
        """Implementar delete_document"""
        try:
            collection = params.get("collection")
            document_id = params.get("document_id")

            if collection == "users":
                self.service.delete_user(document_id)
                return {"success": True, "message": f"Documento {document_id} deletado"}
            else:
                return {"error": f"Collection '{collection}' não suportada"}
        except Exception as e:
            return {"error": str(e)}

    def _list_collections(self) -> Dict:
        """Implementar list_collections"""
        try:
            # Retornar coleções disponíveis
            return {
                "success": True,
                "collections": ["users", "products", "orders"]
            }
        except Exception as e:
            return {"error": str(e)}
```

---

## 5. Subagente Storage

**`src/agents/storage_subagent.py`:**

```python
import json
from typing import Any, Dict
from src.config.claude import client, MODEL, TEMPERATURE, MAX_TOKENS
from src.services.storage_service import StorageService
from src.tools.storage_tools import STORAGE_TOOLS

class StorageSubagent:
    """Subagente especializado em operações Cloud Storage"""

    def __init__(self):
        self.service = StorageService()
        self.tools = STORAGE_TOOLS
        self.system_prompt = """Você é um especialista em gerenciar arquivos no Cloud Storage.

Suas responsabilidades:
1. Listar e consultar arquivos
2. Obter metadados e URLs assinadas
3. Copiar, mover e deletar arquivos
4. Fornecer informações sobre armazenamento

Sempre considere a segurança ao gerar URLs assinadas.
Se uma operação falhar, explique o motivo de forma clara."""

    def process_query(self, user_query: str) -> Dict[str, Any]:
        """Processar query do usuário usando agente"""
        try:
            messages = [
                {"role": "user", "content": user_query}
            ]

            response = client.messages.create(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                temperature=TEMPERATURE,
                system=self.system_prompt,
                tools=self.tools,
                messages=messages
            )

            # Processar resposta e tool calls
            return self._handle_response(response, messages)

        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "message": "Erro ao processar query Storage"
            }

    def _handle_response(self, response, messages):
        """Processar resposta e executar tool calls"""
        while response.stop_reason == "tool_use":
            # Encontrar tool calls
            tool_calls = [
                block for block in response.content
                if block.type == "tool_use"
            ]

            tool_results = []
            for tool_call in tool_calls:
                result = self._execute_tool(tool_call.name, tool_call.input)
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tool_call.id,
                    "content": json.dumps(result)
                })

            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user", "content": tool_results})

            response = client.messages.create(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                temperature=TEMPERATURE,
                system=self.system_prompt,
                tools=self.tools,
                messages=messages
            )

        final_text = ""
        for block in response.content:
            if hasattr(block, "text"):
                final_text += block.text

        return {
            "success": True,
            "result": final_text,
            "stop_reason": response.stop_reason
        }

    def _execute_tool(self, tool_name: str, tool_input: Dict) -> Dict:
        """Executar tool específica"""
        try:
            if tool_name == "list_files":
                return self._list_files(tool_input)
            elif tool_name == "get_file_metadata":
                return self._get_file_metadata(tool_input)
            elif tool_name == "get_signed_url":
                return self._get_signed_url(tool_input)
            elif tool_name == "delete_file":
                return self._delete_file(tool_input)
            elif tool_name == "copy_file":
                return self._copy_file(tool_input)
            else:
                return {"error": f"Tool desconhecida: {tool_name}"}
        except Exception as e:
            return {"error": str(e)}

    def _list_files(self, params: Dict) -> Dict:
        """Implementar list_files"""
        try:
            prefix = params.get("prefix", "")
            limit = params.get("limit", 50)

            files = self.service.list_files(prefix)
            return {
                "success": True,
                "count": len(files),
                "files": files[:limit]
            }
        except Exception as e:
            return {"error": str(e)}

    def _get_file_metadata(self, params: Dict) -> Dict:
        """Implementar get_file_metadata"""
        try:
            filename = params.get("filename")
            metadata = self.service.get_file_metadata(filename)
            return {
                "success": True,
                "metadata": metadata
            }
        except Exception as e:
            return {"error": str(e)}

    def _get_signed_url(self, params: Dict) -> Dict:
        """Implementar get_signed_url"""
        try:
            filename = params.get("filename")
            expiration_hours = params.get("expiration_hours", 1)

            url = self.service.get_signed_url(filename, expiration_hours)
            return {
                "success": True,
                "url": url,
                "expires_in_hours": expiration_hours
            }
        except Exception as e:
            return {"error": str(e)}

    def _delete_file(self, params: Dict) -> Dict:
        """Implementar delete_file"""
        try:
            filename = params.get("filename")
            self.service.delete_file(filename)
            return {
                "success": True,
                "message": f"Arquivo {filename} deletado"
            }
        except Exception as e:
            return {"error": str(e)}

    def _copy_file(self, params: Dict) -> Dict:
        """Implementar copy_file"""
        try:
            source = params.get("source")
            destination = params.get("destination")

            result = self.service.copy_file(source, destination)
            return {
                "success": True,
                "message": f"Arquivo copiado de {source} para {destination}"
            }
        except Exception as e:
            return {"error": str(e)}
```

---

## 6. Agente Principal

**`src/agents/main_agent.py`:**

```python
import json
from typing import Any, Dict, List
from src.config.claude import client, MODEL, TEMPERATURE, MAX_TOKENS
from src.agents.firestore_subagent import FirestoreSubagent
from src.agents.storage_subagent import StorageSubagent

class MainAgent:
    """Agente principal que orquestra subagentes"""

    def __init__(self):
        self.firestore_agent = FirestoreSubagent()
        self.storage_agent = StorageSubagent()
        
        self.system_prompt = """Você é um assistente inteligente de gerenciamento de dados e arquivos.

Você pode delegar tarefas a dois especialistas:

1. **Firestore Agent** - Para consultar e manipular dados:
   - Consultar usuários, produtos, pedidos
   - Criar, atualizar, deletar documentos
   - Fazer queries avançadas

2. **Storage Agent** - Para gerenciar arquivos:
   - Listar e consultar arquivos
   - Obter URLs para download
   - Copiar, mover ou deletar arquivos

Para cada requisição do usuário:
1. Analise o tipo de operação (dados ou arquivos)
2. Delegue ao agente apropriado
3. Agregue os resultados de forma clara e útil

Se a requisição envolver ambos (dados + arquivos), coordene os agentes."""

        # Tool para delegar ao Firestore Agent
        self.delegation_tools = [
            {
                "name": "delegate_to_firestore_agent",
                "description": "Delegar tarefa ao Firestore Agent para operações de banco de dados",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "task": {
                            "type": "string",
                            "description": "Descrição clara da tarefa"
                        }
                    },
                    "required": ["task"]
                }
            },
            {
                "name": "delegate_to_storage_agent",
                "description": "Delegar tarefa ao Storage Agent para operações com arquivos",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "task": {
                            "type": "string",
                            "description": "Descrição clara da tarefa"
                        }
                    },
                    "required": ["task"]
                }
            }
        ]

    def process_request(self, user_request: str) -> Dict[str, Any]:
        """Processar requisição do usuário"""
        try:
            messages = [
                {"role": "user", "content": user_request}
            ]

            response = client.messages.create(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                temperature=TEMPERATURE,
                system=self.system_prompt,
                tools=self.delegation_tools,
                messages=messages
            )

            return self._handle_response(response, messages)

        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "message": "Erro ao processar requisição"
            }

    def _handle_response(self, response, messages):
        """Processar resposta e delegações"""
        iteration = 0
        max_iterations = 5

        while response.stop_reason == "tool_use" and iteration < max_iterations:
            iteration += 1

            # Encontrar tool calls
            tool_calls = [
                block for block in response.content
                if block.type == "tool_use"
            ]

            tool_results = []
            for tool_call in tool_calls:
                if tool_call.name == "delegate_to_firestore_agent":
                    task = tool_call.input.get("task")
                    result = self.firestore_agent.process_query(task)
                elif tool_call.name == "delegate_to_storage_agent":
                    task = tool_call.input.get("task")
                    result = self.storage_agent.process_query(task)
                else:
                    result = {"error": f"Tool desconhecida: {tool_call.name}"}

                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tool_call.id,
                    "content": json.dumps(result)
                })

            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user", "content": tool_results})

            response = client.messages.create(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                temperature=TEMPERATURE,
                system=self.system_prompt,
                tools=self.delegation_tools,
                messages=messages
            )

        # Extrair resposta final
        final_text = ""
        for block in response.content:
            if hasattr(block, "text"):
                final_text += block.text

        return {
            "success": True,
            "response": final_text,
            "iterations": iteration
        }
```

---

## 7. Rotas FastAPI para Agente

**`src/routes/agent.py`:**

```python
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from src.agents.main_agent import MainAgent

router = APIRouter(prefix="/api/agent", tags=["agent"])

# Inicializar agente
agent = MainAgent()

class AgentRequest(BaseModel):
    query: str

class AgentResponse(BaseModel):
    success: bool
    response: str
    iterations: int = 0
    error: str = None

@router.post("/query", response_model=AgentResponse)
async def query_agent(request: AgentRequest):
    """Enviar query ao agente principal"""
    try:
        result = agent.process_request(request.query)
        return AgentResponse(
            success=result.get("success", False),
            response=result.get("response", ""),
            iterations=result.get("iterations", 0),
            error=result.get("error")
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/health")
async def health_check():
    """Health check do agente"""
    return {
        "status": "ok",
        "model": "claude-3-5-sonnet-20241022",
        "firestore_agent": "ready",
        "storage_agent": "ready"
    }

@router.get("/capabilities")
async def get_capabilities():
    """Listar capabilities do agente"""
    return {
        "agents": {
            "firestore": {
                "description": "Gerencia dados no Firestore",
                "operations": ["query", "create", "update", "delete"]
            },
            "storage": {
                "description": "Gerencia arquivos no Cloud Storage",
                "operations": ["list", "download", "delete", "copy"]
            }
        },
        "environment": {
            "local_emulator": "Suportado",
            "cloud_gcp": "Suportado"
        }
    }
```

---

## 8. Integração com Main FastAPI

**`src/main.py`** (atualizar):

```python
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from src.routes import agent, users, files

app = FastAPI(title="bk-assistente API")

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Incluir rotas
app.include_router(agent.router)
app.include_router(users.router)
app.include_router(files.router)

@app.get("/health")
async def health():
    return {"status": "ok"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=3000)
```

---

## 9. Variáveis de Ambiente

Atualizar `.env.local`:

```env
# Emuladores (local) ou Cloud (produção)
FIRESTORE_EMULATOR_HOST=localhost:8080
GCLOUD_STORAGE_EMULATOR_HOST=http://localhost:5001
GOOGLE_CLOUD_PROJECT=local-dev-project
GOOGLE_CLOUD_BUCKET=local-dev-bucket

# Claude API
ANTHROPIC_API_KEY=sk-ant-xxxxxxxxxxxxx
CLAUDE_MODEL=claude-3-5-sonnet-20241022
CLAUDE_TEMPERATURE=0.7
CLAUDE_MAX_TOKENS=4096

# Produção (comentar/remover para local)
# GOOGLE_APPLICATION_CREDENTIALS=./path/to/credentials.json
```

---

## 10. Exemplos de Uso

### Via CLI

**`scripts/test_agent.py`:**

```python
import os
from src.agents.main_agent import MainAgent

def main():
    agent = MainAgent()

    # Exemplos de queries
    queries = [
        "Crie um novo usuário chamado João com email joao@example.com",
        "Liste todos os usuários cadastrados",
        "Quais são os arquivos recentes no storage?",
        "Gere uma URL para download do arquivo 'report.pdf'",
        "Crie um usuário e salve um arquivo referenciando-o"
    ]

    for query in queries:
        print(f"\n{'='*60}")
        print(f"Query: {query}")
        print(f"{'='*60}")
        
        result = agent.process_request(query)
        
        print(f"Sucesso: {result['success']}")
        print(f"Iterações: {result.get('iterations', 0)}")
        print(f"\nResposta:\n{result['response']}")
        
        if result.get('error'):
            print(f"Erro: {result['error']}")

if __name__ == "__main__":
    main()
```

Executar:
```bash
FIRESTORE_EMULATOR_HOST=localhost:8080 \
GCLOUD_STORAGE_EMULATOR_HOST=http://localhost:5001 \
ANTHROPIC_API_KEY=sk-ant-xxxxx \
python scripts/test_agent.py
```

### Via API REST

```bash
# Criar usuário através do agente
curl -X POST "http://localhost:3000/api/agent/query" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "Crie um novo usuário com nome Maria e email maria@example.com"
  }'

# Listar arquivos
curl -X POST "http://localhost:3000/api/agent/query" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "Quais são os 5 arquivos mais recentes no storage?"
  }'

# Consulta complexa
curl -X POST "http://localhost:3000/api/agent/query" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "Mostre todos os usuários e quantos arquivos cada um tem"
  }'
```

---

## 11. Testes

**`tests/test_agents.py`:**

```python
import pytest
import os
from src.agents.main_agent import MainAgent
from src.agents.firestore_subagent import FirestoreSubagent
from src.agents.storage_subagent import StorageSubagent

@pytest.fixture
def setup_env():
    """Setup variáveis de ambiente para testes"""
    os.environ["FIRESTORE_EMULATOR_HOST"] = "localhost:8080"
    os.environ["GCLOUD_STORAGE_EMULATOR_HOST"] = "http://localhost:5001"
    os.environ["GOOGLE_CLOUD_PROJECT"] = "test-project"
    os.environ["GOOGLE_CLOUD_BUCKET"] = "test-bucket"
    yield

class TestFirestoreSubagent:
    def test_query_users(self, setup_env):
        agent = FirestoreSubagent()
        result = agent.process_query("Liste todos os usuários cadastrados")
        
        assert result["success"] == True
        assert "result" in result

    def test_create_user(self, setup_env):
        agent = FirestoreSubagent()
        result = agent.process_query("Crie um novo usuário com nome Test User")
        
        assert result["success"] == True

class TestStorageSubagent:
    def test_list_files(self, setup_env):
        agent = StorageSubagent()
        result = agent.process_query("Liste todos os arquivos no storage")
        
        assert result["success"] == True
        assert "result" in result

class TestMainAgent:
    def test_process_request(self, setup_env):
        agent = MainAgent()
        result = agent.process_request("Quantos usuários temos cadastrados?")
        
        assert result["success"] == True
        assert "response" in result
        assert result["iterations"] >= 0

    def test_complex_query(self, setup_env):
        agent = MainAgent()
        result = agent.process_request(
            "Crie um usuário chamado Alice e liste todos os arquivos"
        )
        
        assert result["success"] == True
```

Executar:
```bash
pytest -v tests/test_agents.py
```

---

## 12. Produção: Local vs Cloud

### Configuração Transparente

O sistema detecta automaticamente o ambiente:

```python
# Em src/config/firestore.py
if os.getenv("FIRESTORE_EMULATOR_HOST"):
    print("🔥 Usando Firestore Emulator (LOCAL)")
else:
    print("☁️  Usando Cloud Firestore (PRODUÇÃO)")
```

### Deploy Local (com emuladores)

```bash
# Terminal 1: Emuladores
make emulator-ui

# Terminal 2: API + Agentes
ANTHROPIC_API_KEY=sk-ant-xxxxx make dev
```

### Deploy Produção (GCP)

```bash
# Remover variáveis de emulator
unset FIRESTORE_EMULATOR_HOST
unset GCLOUD_STORAGE_EMULATOR_HOST

# Adicionar credenciais
export GOOGLE_APPLICATION_CREDENTIALS=/path/to/credentials.json

# Rodar aplicação
python -m uvicorn src.main:app --host 0.0.0.0 --port 3000
```

---

## 13. Fluxo de Requisição Completo

```
Usuário (HTTP)
    ↓
FastAPI /api/agent/query
    ↓
MainAgent.process_request()
    ↓
Claude API (com tools de delegação)
    ↓
┌─────────────────────────────────────┐
│ Análise: dados ou arquivos?         │
└─────────────────────────────────────┘
    ↙                              ↘
FirestoreSubagent             StorageSubagent
    ↓                              ↓
Claude API (com tools)       Claude API (com tools)
    ↓                              ↓
execute_tool()               execute_tool()
    ↓                              ↓
FirestoreService             StorageService
    ↓                              ↓
Firestore/Emulator          Storage/Emulator
    ↑                              ↑
└──────────────────────────────────┘
    ↓
Resultado agregado
    ↓
Resposta natural em texto
    ↓
Usuário (JSON)
```

---

## 14. Melhorias Futuras

- [ ] Autenticação e autorização por usuário
- [ ] Rate limiting e quotas
- [ ] Logging e auditoria completos
- [ ] Cache de queries frequentes
- [ ] Suporte a mais subagentes (Analytics, Recommendations)
- [ ] Feedback do usuário para melhorar respostas
- [ ] Integração com webhooks (Jira, Confluence, GitHub)
- [ ] Processamento assíncrono para operações longas

---

## Referências

- [Anthropic SDK Documentation](https://docs.anthropic.com)
- [Claude API Tool Use](https://docs.anthropic.com/en/docs/build-a-system-prompt-for-claude)
- [Firebase Admin SDK Python](https://firebase.google.com/docs/database/admin/start)
- [FastAPI](https://fastapi.tiangolo.com/)
