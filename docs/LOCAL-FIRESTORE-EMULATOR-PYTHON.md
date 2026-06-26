# Instalação e Configuração do Firestore e Cloud Storage Emulator Localmente com Python

## Visão Geral

O **Google Cloud Firestore Emulator** e **Cloud Storage Emulator** (parte do Firebase Emulator Suite) simulam os serviços do Google Cloud localmente, permitindo desenvolvimento e testes sem custos e sem dependência da conectividade com Google Cloud.

### Benefícios
- ✅ Desenvolvimento offline
- ✅ Testes isolados sem afetar dados reais
- ✅ Zero custos
- ✅ Rápido feedback durante desenvolvimento
- ✅ Debugging com ferramentas UI integradas
- ✅ Integração perfeita com Firebase Admin SDK para Python

---

## Pré-requisitos

### 1. Python 3.9+

```bash
# Verificar versão instalada
python --version

# Se não estiver instalado
# macOS
brew install python@3.11

# Ubuntu/Debian
sudo apt-get install python3.11 python3.11-venv python3-pip

# Windows
# Baixar em https://www.python.org/downloads/
```

### 2. Java Runtime Environment (JRE)
O emulator requer Java 11+.

```bash
# Verificar versão instalada
java -version

# Se não estiver instalado (Linux/macOS)
brew install openjdk@11  # macOS
sudo apt-get install openjdk-11-jre  # Ubuntu/Debian
```

### 3. Google Cloud SDK

```bash
# Instalar Google Cloud SDK
curl https://sdk.cloud.google.com | bash
exec -l $SHELL  # Reiniciar shell

# Ou via package manager
brew install --cask google-cloud-sdk  # macOS
sudo apt-get install google-cloud-sdk  # Ubuntu

# Verificar instalação
gcloud --version
```

### 4. Firebase Tools (para Cloud Storage)

```bash
# Instalar Node.js e npm (necessário para firebase-tools)
brew install node  # macOS
sudo apt-get install nodejs npm  # Ubuntu

# Instalar firebase-tools globalmente
npm install -g firebase-tools

# Verificar instalação
firebase --version
```

---

## Instalação dos Emuladores

### 1. Google Cloud Firestore Emulator

```bash
# Instalar componente emulator
gcloud components install cloud-firestore-emulator

# Verificar instalação
gcloud beta emulators firestore start --help
```

### 2. Firebase Emulator Suite (para Storage)

```bash
# Já instalado com firebase-tools
firebase emulators:start --help
```

---

## Iniciar os Emuladores

### Opção 1: Firestore Only

```bash
# Iniciar em porta padrão (8080)
gcloud beta emulators firestore start

# Output esperado:
# ┌─────────────────────────────────────────────────────────────────┐
# │ Cloud Firestore emulator started on localhost:8080              │
# │ Environment variable "FIRESTORE_EMULATOR_HOST" set to          │
# │ "localhost:8080"                                                │
# └─────────────────────────────────────────────────────────────────┘
```

### Opção 2: Firebase Emulator Suite (Firestore + Storage + Auth)

```bash
# Iniciar suite completa com UI
firebase emulators:start --ui

# Apenas Firestore e Storage
firebase emulators:start --only firestore,storage

# Output esperado:
# ✔  Hub started at http://localhost:4400
# ✔  Storage emulator started at http://127.0.0.1:9199
# ✔  Firestore emulator started at http://127.0.0.1:8080
# 
# Emulator UI: http://localhost:4000
```

### Opção 3: Docker Compose (Recomendado)

Criar `docker-compose.dev.yml` na raiz do projeto:

```yaml
version: '3.8'

services:
  firebase-emulator:
    image: node:18-alpine
    working_dir: /app
    ports:
      - "4000:4000"        # Emulator UI
      - "9099:9099"        # Auth
      - "8080:8080"        # Firestore
      - "5001:5001"        # Storage
    environment:
      - FIREBASE_EMULATOR_HOST=0.0.0.0:9099
    volumes:
      - .:/app
      - /app/node_modules
    command: >
      sh -c "npm install -g firebase-tools &&
             firebase emulators:start --import=./emulator-data --export-on-exit"

  # Sua aplicação Python
  api:
    build:
      context: .
      dockerfile: Dockerfile.dev
    ports:
      - "3000:3000"
    environment:
      - FIRESTORE_EMULATOR_HOST=firebase-emulator:8080
      - GCLOUD_STORAGE_EMULATOR_HOST=http://firebase-emulator:5001
      - GOOGLE_CLOUD_PROJECT=local-dev-project
      - GOOGLE_CLOUD_BUCKET=local-dev-bucket
    depends_on:
      - firebase-emulator
    volumes:
      - .:/app
    command: python -m uvicorn src.main:app --host 0.0.0.0 --port 3000 --reload
```

**`Dockerfile.dev`:**

```dockerfile
FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["python", "-m", "uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "3000"]
```

Iniciar:
```bash
docker-compose -f docker-compose.dev.yml up
```

---

## Configurar Aplicação Python

### 1. Criar Ambiente Virtual

```bash
# Criar venv
python3.11 -m venv venv

# Ativar (Linux/macOS)
source venv/bin/activate

# Ativar (Windows)
venv\Scripts\activate
```

### 2. Instalar Dependências

**`requirements.txt`:**

```
firebase-admin==6.2.0
google-cloud-firestore==2.12.0
google-cloud-storage==2.10.0
python-dotenv==1.0.0
fastapi==0.104.1
uvicorn==0.24.0
pytest==7.4.3
pytest-asyncio==0.21.1
python-multipart==0.0.6
```

Instalar:
```bash
pip install -r requirements.txt
```

### 3. Variáveis de Ambiente

Criar `.env.local`:

```env
# Desenvolvimento (local)
FIRESTORE_EMULATOR_HOST=localhost:8080
GCLOUD_STORAGE_EMULATOR_HOST=http://localhost:5001
GOOGLE_CLOUD_PROJECT=local-dev-project
GOOGLE_CLOUD_BUCKET=local-dev-bucket

# Produção (comentar/remover para produção)
# GOOGLE_APPLICATION_CREDENTIALS=./path/to/credentials.json
```

### 4. Inicializar Firebase Admin SDK

**`src/config/firestore.py`:**

```python
import os
import firebase_admin
from firebase_admin import credentials, firestore
from google.cloud import firestore as firestore_client

# Verificar se usando emulator
FIRESTORE_EMULATOR_HOST = os.getenv("FIRESTORE_EMULATOR_HOST")
GOOGLE_CLOUD_PROJECT = os.getenv("GOOGLE_CLOUD_PROJECT", "local-dev-project")

if FIRESTORE_EMULATOR_HOST:
    print(f"🔥 Usando Firestore Emulator em {FIRESTORE_EMULATOR_HOST}")
    os.environ["GOOGLE_CLOUD_PROJECT"] = GOOGLE_CLOUD_PROJECT

# Inicializar Firebase Admin
try:
    app = firebase_admin.get_app()
except ValueError:
    # Credentials não necessárias para emulator
    if not os.getenv("GOOGLE_APPLICATION_CREDENTIALS"):
        firebase_admin.initialize_app(
            options={
                "projectId": GOOGLE_CLOUD_PROJECT,
            }
        )
    else:
        # Produção: usar credentials
        cred = credentials.Certificate(os.getenv("GOOGLE_APPLICATION_CREDENTIALS"))
        firebase_admin.initialize_app(cred)

# Obter cliente Firestore
db = firestore.client()

if FIRESTORE_EMULATOR_HOST:
    print("✅ Firestore Emulator conectado")

__all__ = ["db"]
```

**`src/config/storage.py`:**

```python
import os
from google.cloud import storage

GCLOUD_STORAGE_EMULATOR_HOST = os.getenv("GCLOUD_STORAGE_EMULATOR_HOST")
GOOGLE_CLOUD_PROJECT = os.getenv("GOOGLE_CLOUD_PROJECT", "local-dev-project")
GOOGLE_CLOUD_BUCKET = os.getenv("GOOGLE_CLOUD_BUCKET", "local-dev-bucket")

if GCLOUD_STORAGE_EMULATOR_HOST:
    print(f"☁️  Usando Cloud Storage Emulator em {GCLOUD_STORAGE_EMULATOR_HOST}")
    os.environ["STORAGE_EMULATOR_HOST"] = GCLOUD_STORAGE_EMULATOR_HOST

# Inicializar cliente Storage
storage_client = storage.Client(project=GOOGLE_CLOUD_PROJECT)
bucket = storage_client.bucket(GOOGLE_CLOUD_BUCKET)

if GCLOUD_STORAGE_EMULATOR_HOST:
    print("✅ Cloud Storage Emulator conectado")

__all__ = ["storage_client", "bucket"]
```

---

## Exemplo Prático: Firestore CRUD

### Serviço Firestore

**`src/services/firestore_service.py`:**

```python
from datetime import datetime
from src.config.firestore import db
from typing import Optional, List, Dict, Any

class FirestoreService:
    """Serviço para operações CRUD no Firestore"""

    @staticmethod
    def create_user(user_id: str, user_data: Dict[str, Any]) -> Dict[str, Any]:
        """Criar novo usuário"""
        try:
            user_data["created_at"] = datetime.now()
            user_data["updated_at"] = datetime.now()
            
            db.collection("users").document(user_id).set(user_data)
            print(f"✅ Usuário criado: {user_id}")
            
            return {"id": user_id, **user_data}
        except Exception as e:
            print(f"❌ Erro ao criar usuário: {e}")
            raise

    @staticmethod
    def get_user(user_id: str) -> Optional[Dict[str, Any]]:
        """Buscar usuário por ID"""
        try:
            doc = db.collection("users").document(user_id).get()
            
            if not doc.exists:
                print("❌ Usuário não encontrado")
                return None
            
            return {"id": doc.id, **doc.to_dict()}
        except Exception as e:
            print(f"❌ Erro ao buscar usuário: {e}")
            raise

    @staticmethod
    def update_user(user_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
        """Atualizar usuário"""
        try:
            updates["updated_at"] = datetime.now()
            db.collection("users").document(user_id).update(updates)
            print(f"✅ Usuário atualizado: {user_id}")
            
            return {"id": user_id, **updates}
        except Exception as e:
            print(f"❌ Erro ao atualizar usuário: {e}")
            raise

    @staticmethod
    def delete_user(user_id: str) -> bool:
        """Deletar usuário"""
        try:
            db.collection("users").document(user_id).delete()
            print(f"✅ Usuário deletado: {user_id}")
            return True
        except Exception as e:
            print(f"❌ Erro ao deletar usuário: {e}")
            raise

    @staticmethod
    def list_users(limit: int = 10) -> List[Dict[str, Any]]:
        """Listar usuários"""
        try:
            docs = db.collection("users").limit(limit).stream()
            
            users = []
            for doc in docs:
                users.append({"id": doc.id, **doc.to_dict()})
            
            print(f"✅ {len(users)} usuários encontrados")
            return users
        except Exception as e:
            print(f"❌ Erro ao listar usuários: {e}")
            raise

    @staticmethod
    def query_users(field: str, operator: str, value: Any) -> List[Dict[str, Any]]:
        """Query customizada"""
        try:
            query = db.collection("users")
            
            if operator == "==":
                query = query.where(field, "==", value)
            elif operator == "<":
                query = query.where(field, "<", value)
            elif operator == ">":
                query = query.where(field, ">", value)
            elif operator == "<=":
                query = query.where(field, "<=", value)
            elif operator == ">=":
                query = query.where(field, ">=", value)
            
            docs = query.stream()
            
            users = []
            for doc in docs:
                users.append({"id": doc.id, **doc.to_dict()})
            
            print(f"✅ {len(users)} usuários encontrados")
            return users
        except Exception as e:
            print(f"❌ Erro ao fazer query: {e}")
            raise

    @staticmethod
    def batch_create(collection: str, documents: List[Dict[str, Any]]) -> bool:
        """Criar múltiplos documentos em batch"""
        try:
            batch = db.batch()
            
            for i, doc_data in enumerate(documents):
                doc_ref = db.collection(collection).document(str(i))
                batch.set(doc_ref, doc_data)
            
            batch.commit()
            print(f"✅ {len(documents)} documentos criados em batch")
            return True
        except Exception as e:
            print(f"❌ Erro ao criar em batch: {e}")
            raise
```

---

## Exemplo Prático: Cloud Storage CRUD

### Serviço Storage

**`src/services/storage_service.py`:**

```python
import os
from typing import Optional, List, Dict, Any
from src.config.storage import bucket
from google.cloud.exceptions import NotFound

class StorageService:
    """Serviço para operações com Cloud Storage"""

    @staticmethod
    def upload_file(local_path: str, remote_filename: str) -> Dict[str, Any]:
        """Upload de arquivo local para Cloud Storage"""
        try:
            blob = bucket.blob(remote_filename)
            
            blob.upload_from_filename(local_path)
            blob.metadata = {"uploaded_at": str(os.path.getmtime(local_path))}
            
            file_size = os.path.getsize(local_path)
            print(f"✅ Arquivo enviado: {remote_filename} ({file_size} bytes)")
            
            return {
                "filename": remote_filename,
                "size": file_size,
                "uploaded_at": blob.time_created,
            }
        except Exception as e:
            print(f"❌ Erro ao fazer upload: {e}")
            raise

    @staticmethod
    def download_file(remote_filename: str, local_path: str) -> Dict[str, Any]:
        """Download de arquivo do Cloud Storage para local"""
        try:
            blob = bucket.blob(remote_filename)
            blob.download_to_filename(local_path)
            
            file_size = os.path.getsize(local_path)
            print(f"✅ Arquivo baixado: {remote_filename} ({file_size} bytes)")
            
            return {
                "filename": remote_filename,
                "local_path": local_path,
                "size": file_size,
            }
        except NotFound:
            print(f"❌ Arquivo não encontrado: {remote_filename}")
            raise
        except Exception as e:
            print(f"❌ Erro ao fazer download: {e}")
            raise

    @staticmethod
    def list_files(prefix: str = "") -> List[Dict[str, Any]]:
        """Listar arquivos no bucket"""
        try:
            blobs = bucket.list_blobs(prefix=prefix)
            
            files = []
            for blob in blobs:
                files.append({
                    "name": blob.name,
                    "size": blob.size,
                    "created": blob.time_created,
                    "updated": blob.updated,
                    "content_type": blob.content_type,
                })
            
            print(f"✅ {len(files)} arquivo(s) encontrado(s)")
            return files
        except Exception as e:
            print(f"❌ Erro ao listar arquivos: {e}")
            raise

    @staticmethod
    def get_file_metadata(remote_filename: str) -> Dict[str, Any]:
        """Obter metadados do arquivo"""
        try:
            blob = bucket.blob(remote_filename)
            blob.reload()
            
            print(f"✅ Metadados obtidos: {remote_filename}")
            
            return {
                "name": blob.name,
                "size": blob.size,
                "content_type": blob.content_type,
                "created": blob.time_created,
                "updated": blob.updated,
                "etag": blob.etag,
                "md5_hash": blob.md5_hash,
            }
        except NotFound:
            print(f"❌ Arquivo não encontrado: {remote_filename}")
            raise
        except Exception as e:
            print(f"❌ Erro ao obter metadados: {e}")
            raise

    @staticmethod
    def delete_file(remote_filename: str) -> bool:
        """Deletar arquivo"""
        try:
            blob = bucket.blob(remote_filename)
            blob.delete()
            
            print(f"✅ Arquivo deletado: {remote_filename}")
            return True
        except NotFound:
            print(f"❌ Arquivo não encontrado: {remote_filename}")
            raise
        except Exception as e:
            print(f"❌ Erro ao deletar arquivo: {e}")
            raise

    @staticmethod
    def delete_files(filenames: List[str]) -> bool:
        """Deletar múltiplos arquivos"""
        try:
            for filename in filenames:
                StorageService.delete_file(filename)
            
            print(f"✅ {len(filenames)} arquivo(s) deletado(s)")
            return True
        except Exception as e:
            print(f"❌ Erro ao deletar múltiplos arquivos: {e}")
            raise

    @staticmethod
    def get_signed_url(remote_filename: str, expiration_hours: int = 1) -> str:
        """Gerar URL assinada para acesso público temporário"""
        try:
            from datetime import timedelta
            
            blob = bucket.blob(remote_filename)
            
            url = blob.generate_signed_url(
                version="v4",
                expiration=timedelta(hours=expiration_hours),
                method="GET"
            )
            
            print(f"✅ URL gerada para {remote_filename}")
            return url
        except Exception as e:
            print(f"❌ Erro ao gerar URL assinada: {e}")
            raise

    @staticmethod
    def copy_file(source_filename: str, dest_filename: str) -> Dict[str, str]:
        """Copiar arquivo dentro do bucket"""
        try:
            source_blob = bucket.blob(source_filename)
            dest_blob = bucket.copy_blob(source_blob, bucket, new_name=dest_filename)
            
            print(f"✅ Arquivo copiado: {source_filename} → {dest_filename}")
            return {
                "source": source_filename,
                "destination": dest_filename,
            }
        except Exception as e:
            print(f"❌ Erro ao copiar arquivo: {e}")
            raise

    @staticmethod
    def move_file(source_filename: str, dest_filename: str) -> Dict[str, str]:
        """Mover/renomear arquivo"""
        try:
            StorageService.copy_file(source_filename, dest_filename)
            StorageService.delete_file(source_filename)
            
            print(f"✅ Arquivo movido: {source_filename} → {dest_filename}")
            return {
                "source": source_filename,
                "destination": dest_filename,
            }
        except Exception as e:
            print(f"❌ Erro ao mover arquivo: {e}")
            raise
```

---

## Exemplo: API FastAPI com Firestore e Storage

**`src/main.py`:**

```python
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import FileResponse
import tempfile
import os
from src.services.firestore_service import FirestoreService
from src.services.storage_service import StorageService

app = FastAPI(title="bk-assistente API")

# ============== FIRESTORE ROUTES ==============

@app.post("/users")
async def create_user(user_id: str, name: str, email: str):
    """Criar usuário"""
    try:
        result = FirestoreService.create_user(
            user_id,
            {"name": name, "email": email}
        )
        return {"success": True, "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/users/{user_id}")
async def get_user(user_id: str):
    """Buscar usuário"""
    try:
        user = FirestoreService.get_user(user_id)
        if not user:
            raise HTTPException(status_code=404, detail="Usuário não encontrado")
        return {"success": True, "data": user}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/users")
async def list_users(limit: int = 10):
    """Listar usuários"""
    try:
        users = FirestoreService.list_users(limit)
        return {"success": True, "data": users}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.put("/users/{user_id}")
async def update_user(user_id: str, name: str = None, email: str = None):
    """Atualizar usuário"""
    try:
        updates = {}
        if name:
            updates["name"] = name
        if email:
            updates["email"] = email
        
        result = FirestoreService.update_user(user_id, updates)
        return {"success": True, "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/users/{user_id}")
async def delete_user(user_id: str):
    """Deletar usuário"""
    try:
        FirestoreService.delete_user(user_id)
        return {"success": True, "message": "Usuário deletado"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ============== STORAGE ROUTES ==============

@app.post("/files/upload")
async def upload_file(file: UploadFile = File(...)):
    """Upload de arquivo"""
    try:
        # Salvar arquivo temporário
        with tempfile.NamedTemporaryFile(delete=False) as tmp:
            tmp.write(await file.read())
            tmp_path = tmp.name
        
        # Upload para Storage
        result = StorageService.upload_file(tmp_path, file.filename)
        
        # Limpar arquivo temporário
        os.unlink(tmp_path)
        
        return {"success": True, "data": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/files")
async def list_files(prefix: str = ""):
    """Listar arquivos"""
    try:
        files = StorageService.list_files(prefix)
        return {"success": True, "data": files}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/files/{filename}/metadata")
async def get_file_metadata(filename: str):
    """Obter metadados do arquivo"""
    try:
        metadata = StorageService.get_file_metadata(filename)
        return {"success": True, "data": metadata}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/files/{filename}/download")
async def download_file(filename: str):
    """Baixar arquivo"""
    try:
        with tempfile.NamedTemporaryFile(delete=False) as tmp:
            StorageService.download_file(filename, tmp.name)
            return FileResponse(tmp.name, filename=filename)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/files/{filename}")
async def delete_file(filename: str):
    """Deletar arquivo"""
    try:
        StorageService.delete_file(filename)
        return {"success": True, "message": "Arquivo deletado"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/health")
async def health_check():
    """Health check"""
    return {"status": "ok"}
```

---

## Testes Automatizados com pytest

### Setup Pytest com Emulators

**`conftest.py`:**

```python
import os
import pytest
from firebase_admin import credentials, firestore
import firebase_admin

@pytest.fixture(scope="session", autouse=True)
def setup_emulators():
    """Configurar emuladores antes de rodar testes"""
    os.environ["FIRESTORE_EMULATOR_HOST"] = "localhost:8080"
    os.environ["GCLOUD_STORAGE_EMULATOR_HOST"] = "http://localhost:5001"
    os.environ["GOOGLE_CLOUD_PROJECT"] = "test-project"
    os.environ["GOOGLE_CLOUD_BUCKET"] = "test-bucket"

@pytest.fixture
def db():
    """Fixture do Firestore"""
    try:
        app = firebase_admin.get_app()
    except ValueError:
        firebase_admin.initialize_app(
            options={"projectId": "test-project"}
        )
    
    return firestore.client()

@pytest.fixture
def cleanup_firestore(db):
    """Limpar Firestore após cada teste"""
    yield
    
    # Deletar todos os documentos
    docs = db.collection("users").stream()
    for doc in docs:
        doc.reference.delete()
```

### Exemplo de Testes

**`tests/test_firestore_service.py`:**

```python
import pytest
from src.services.firestore_service import FirestoreService

class TestFirestoreService:
    """Testes para Firestore Service"""

    def test_create_user(self, cleanup_firestore):
        """Testar criação de usuário"""
        result = FirestoreService.create_user("user-123", {
            "name": "João Silva",
            "email": "joao@example.com"
        })
        
        assert result["id"] == "user-123"
        assert result["name"] == "João Silva"

    def test_get_user(self, cleanup_firestore):
        """Testar busca de usuário"""
        FirestoreService.create_user("user-456", {"name": "Maria"})
        user = FirestoreService.get_user("user-456")
        
        assert user is not None
        assert user["name"] == "Maria"

    def test_get_nonexistent_user(self):
        """Testar busca de usuário inexistente"""
        user = FirestoreService.get_user("nonexistent")
        assert user is None

    def test_update_user(self, cleanup_firestore):
        """Testar atualização de usuário"""
        FirestoreService.create_user("user-789", {"name": "Carlos"})
        result = FirestoreService.update_user("user-789", {"email": "carlos@example.com"})
        
        assert result["email"] == "carlos@example.com"

    def test_delete_user(self, cleanup_firestore):
        """Testar deleção de usuário"""
        FirestoreService.create_user("user-999", {"name": "Ana"})
        FirestoreService.delete_user("user-999")
        
        user = FirestoreService.get_user("user-999")
        assert user is None

    def test_list_users(self, cleanup_firestore):
        """Testar listagem de usuários"""
        FirestoreService.create_user("user-1", {"name": "João"})
        FirestoreService.create_user("user-2", {"name": "Maria"})
        
        users = FirestoreService.list_users()
        
        assert len(users) == 2

    def test_query_users(self, cleanup_firestore):
        """Testar query customizada"""
        FirestoreService.create_user("user-1", {
            "name": "João",
            "age": 30
        })
        FirestoreService.create_user("user-2", {
            "name": "Maria",
            "age": 25
        })
        
        results = FirestoreService.query_users("age", ">", 26)
        
        assert len(results) == 1
        assert results[0]["name"] == "João"
```

**`tests/test_storage_service.py`:**

```python
import pytest
import tempfile
import os
from src.services.storage_service import StorageService

class TestStorageService:
    """Testes para Storage Service"""

    @pytest.fixture
    def test_file(self):
        """Criar arquivo de teste"""
        with tempfile.NamedTemporaryFile(mode='w', delete=False) as f:
            f.write("Test content")
            path = f.name
        
        yield path
        
        # Limpeza
        if os.path.exists(path):
            os.unlink(path)

    def test_upload_file(self, test_file, cleanup_storage):
        """Testar upload de arquivo"""
        result = StorageService.upload_file(test_file, "test-upload.txt")
        
        assert result["filename"] == "test-upload.txt"
        assert result["size"] > 0

    def test_list_files(self, test_file, cleanup_storage):
        """Testar listagem de arquivos"""
        StorageService.upload_file(test_file, "file1.txt")
        StorageService.upload_file(test_file, "file2.txt")
        
        files = StorageService.list_files()
        
        assert len(files) >= 2

    def test_download_file(self, test_file, cleanup_storage):
        """Testar download de arquivo"""
        StorageService.upload_file(test_file, "download-test.txt")
        
        with tempfile.NamedTemporaryFile(delete=False) as tmp:
            result = StorageService.download_file("download-test.txt", tmp.name)
            
            assert os.path.exists(tmp.name)
            assert result["size"] > 0
            
            os.unlink(tmp.name)

    def test_get_file_metadata(self, test_file, cleanup_storage):
        """Testar obtenção de metadados"""
        StorageService.upload_file(test_file, "metadata-test.txt")
        
        metadata = StorageService.get_file_metadata("metadata-test.txt")
        
        assert metadata["name"] == "metadata-test.txt"
        assert metadata["size"] > 0

    def test_delete_file(self, test_file, cleanup_storage):
        """Testar deleção de arquivo"""
        StorageService.upload_file(test_file, "delete-test.txt")
        StorageService.delete_file("delete-test.txt")
        
        files = StorageService.list_files()
        filenames = [f["name"] for f in files]
        
        assert "delete-test.txt" not in filenames

@pytest.fixture
def cleanup_storage():
    """Limpar Storage após cada teste"""
    yield
    
    from src.config.storage import bucket
    
    blobs = bucket.list_blobs()
    for blob in blobs:
        blob.delete()
```

Executar testes:
```bash
pytest -v
# Ou com coverage
pytest --cov=src tests/
```

---

## Scripts de Inspeção

### Inspecionar Firestore

**`scripts/inspect_firestore.py`:**

```python
import os
from src.config.firestore import db

def inspect_firestore():
    """Inspecionar dados do Firestore"""
    try:
        print("\n📦 Coleções encontradas:\n")
        
        collections = db.collections()
        for collection in collections:
            print(f"  - {collection.id}")
            
            docs = collection.stream()
            count = 0
            for doc in docs:
                count += 1
                if count <= 3:  # Mostrar primeiros 3
                    print(f"    └─ {doc.id}: {doc.to_dict()}")
            
            if count > 3:
                print(f"    ... e mais {count - 3} documentos")
    
    except Exception as e:
        print(f"Erro: {e}")

if __name__ == "__main__":
    inspect_firestore()
```

Executar:
```bash
FIRESTORE_EMULATOR_HOST=localhost:8080 python scripts/inspect_firestore.py
```

### Inspecionar Cloud Storage

**`scripts/inspect_storage.py`:**

```python
import os
from src.config.storage import bucket

def inspect_storage():
    """Inspecionar arquivos do Cloud Storage"""
    try:
        print("\n📦 Arquivos no Cloud Storage:\n")
        
        blobs = bucket.list_blobs()
        count = 0
        
        for blob in blobs:
            count += 1
            size_kb = blob.size / 1024 if blob.size else 0
            print(f"📄 {blob.name}")
            print(f"   Tamanho: {size_kb:.2f} KB")
            print(f"   Tipo: {blob.content_type}")
            print(f"   Criado: {blob.time_created}\n")
        
        print(f"Total: {count} arquivo(s)\n")
    
    except Exception as e:
        print(f"Erro: {e}")

if __name__ == "__main__":
    inspect_storage()
```

Executar:
```bash
FIRESTORE_EMULATOR_HOST=localhost:8080 GCLOUD_STORAGE_EMULATOR_HOST=http://localhost:5001 python scripts/inspect_storage.py
```

---

## Persistir Dados dos Emuladores

### Com Firebase Emulator

```bash
# Exportar dados ao desligar
firebase emulators:start --export-on-exit ./emulator-data

# Importar dados na próxima execução
firebase emulators:start --import=./emulator-data
```

Estrutura de dados exportados:
```
emulator-data/
├── firestore_export/
│   ├── all_namespaces/
│   │   └── all_kinds/
│   │       └── *.json
│   └── metadata
└── storage_export/
    ├── blobs/
    └── metadata
```

---

## Scripts de Desenvolvimento

**`Makefile`:**

```makefile
.PHONY: help install venv emulator emulator-ui dev test lint clean

help:
	@echo "Comandos disponíveis:"
	@echo "  make install      - Instalar dependências"
	@echo "  make venv         - Criar ambiente virtual"
	@echo "  make emulator     - Iniciar emuladores"
	@echo "  make emulator-ui  - Iniciar emuladores com UI"
	@echo "  make dev          - Rodar aplicação em desenvolvimento"
	@echo "  make test         - Rodar testes"
	@echo "  make lint         - Lint código"
	@echo "  make clean        - Limpar arquivos temporários"

install:
	pip install -r requirements.txt

venv:
	python3.11 -m venv venv
	source venv/bin/activate

emulator:
	firebase emulators:start --only firestore,storage

emulator-ui:
	firebase emulators:start --import=./emulator-data --export-on-exit --ui

dev:
	FIRESTORE_EMULATOR_HOST=localhost:8080 GCLOUD_STORAGE_EMULATOR_HOST=http://localhost:5001 \
	python -m uvicorn src.main:app --host 0.0.0.0 --port 3000 --reload

test:
	FIRESTORE_EMULATOR_HOST=localhost:8080 GCLOUD_STORAGE_EMULATOR_HOST=http://localhost:5001 \
	pytest -v --cov=src tests/

lint:
	black src tests
	flake8 src tests
	mypy src

clean:
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	rm -rf .pytest_cache .coverage htmlcov
```

Workflow recomendado:

```bash
# Setup inicial
make venv
make install

# Terminal 1: Emuladores
make emulator-ui

# Terminal 2: Aplicação
make dev

# Terminal 3: Testes
make test
```

---

## Troubleshooting

### Problema: "Firebase Emulator not found"

```bash
# Verificar instalação
firebase --version

# Reinstalar
npm uninstall -g firebase-tools
npm install -g firebase-tools
```

### Problema: "FIRESTORE_EMULATOR_HOST not set"

```bash
# Exportar variável
export FIRESTORE_EMULATOR_HOST=localhost:8080
export GCLOUD_STORAGE_EMULATOR_HOST=http://localhost:5001

# Ou usar no comando
FIRESTORE_EMULATOR_HOST=localhost:8080 python script.py
```

### Problema: Port 8080 ou 5001 já em uso

```bash
# Listar processos
lsof -i :8080
lsof -i :5001

# Matar processo
kill -9 <PID>

# Ou usar portas diferentes
firebase emulators:start --only firestore --project demo
```

### Problema: "Connection refused"

```bash
# Verificar se emulator está rodando
curl http://localhost:8080

# Aguardar inicialização
sleep 5
python script.py
```

### Problema: Permissão negada em Linux/macOS

```bash
# Adicionar permissão ao Java
chmod +x $(which java)

# Ou instalar Java corretamente
brew install openjdk@11
```

---

## Estrutura de Projeto Recomendada

```
bk-assistente/
├── src/
│   ├── __init__.py
│   ├── main.py                 # Aplicação principal (FastAPI)
│   ├── config/
│   │   ├── __init__.py
│   │   ├── firestore.py       # Inicialização Firestore
│   │   └── storage.py         # Inicialização Storage
│   ├── services/
│   │   ├── __init__.py
│   │   ├── firestore_service.py
│   │   └── storage_service.py
│   └── routes/
│       ├── __init__.py
│       ├── users.py
│       └── files.py
├── tests/
│   ├── __init__.py
│   ├── conftest.py
│   ├── test_firestore_service.py
│   └── test_storage_service.py
├── scripts/
│   ├── inspect_firestore.py
│   └── inspect_storage.py
├── .env.local                  # Variáveis de ambiente
├── requirements.txt            # Dependências Python
├── Dockerfile.dev             # Para desenvolvimento
├── docker-compose.dev.yml     # Emuladores + App
├── Makefile                   # Scripts de desenvolvimento
├── pytest.ini                 # Configuração Pytest
└── README.md
```

---

## Migrar para Produção

Quando pronto para deploy no GCP:

1. **Remover variáveis de emulator** do `.env`
2. **Adicionar credenciais** do GCP (`GOOGLE_APPLICATION_CREDENTIALS`)
3. **Código continua igual** - Firebase SDK detecta automaticamente

```python
# Seu código funcionará em ambos os ambientes
import os

if os.getenv("FIRESTORE_EMULATOR_HOST"):
    # Desenvolvimento: conecta aos emuladores
    print("Usando emuladores")
else:
    # Produção: conecta aos serviços reais do GCP
    print("Usando serviços GCP")
```

---

## Referências

- [Firebase Admin SDK para Python](https://firebase.google.com/docs/database/admin/start?hl=pt-br)
- [Firebase Emulator Suite](https://firebase.google.com/docs/emulator-suite)
- [Google Cloud Firestore Python Client](https://cloud.google.com/python/docs/reference/firestore/latest)
- [Google Cloud Storage Python Client](https://cloud.google.com/python/docs/reference/storage/latest)
- [FastAPI](https://fastapi.tiangolo.com/)
- [Pytest](https://docs.pytest.org/)
