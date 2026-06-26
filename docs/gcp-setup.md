# 🚀 Guia de Setup - Google Cloud Platform

## Pré-requisitos

- Conta GCP com projeto criado
- `gcloud` CLI instalado
- `terraform` >= 1.0
- Docker instalado
- Node.js 20+ instalado
- `kubectl` (para debug)

---

## 1. Autenticação e Projeto GCP

```bash
# Login com sua conta Google
gcloud auth login

# Definir projeto padrão
gcloud config set project seu-projeto-gcp

# Verificar projeto atual
gcloud config list
```

---

## 2. Habilitar APIs Necessárias

```bash
# Cloud Run
gcloud services enable run.googleapis.com

# Firestore
gcloud services enable firestore.googleapis.com

# Cloud SQL Admin
gcloud services enable sqladmin.googleapis.com

# Memorystore (Redis)
gcloud services enable redis.googleapis.com

# Cloud Logging
gcloud services enable logging.googleapis.com

# Cloud Monitoring
gcloud services enable monitoring.googleapis.com

# Cloud Trace
gcloud services enable cloudtrace.googleapis.com

# Cloud Build
gcloud services enable cloudbuild.googleapis.com

# Artifact Registry
gcloud services enable artifactregistry.googleapis.com

# Cloud Tasks
gcloud services enable cloudtasks.googleapis.com

# Pub/Sub
gcloud services enable pubsub.googleapis.com

# Cloud Functions
gcloud services enable cloudfunctions.googleapis.com

# Secret Manager
gcloud services enable secretmanager.googleapis.com

# Cloud Scheduler
gcloud services enable cloudscheduler.googleapis.com
```

---

## 3. Criar Service Accounts

### 3.1 Service Account para Cloud Run

```bash
# Criar service account
gcloud iam service-accounts create assistente-api \
  --display-name="Assistente API Service Account"

# Atribuir roles necessárias
gcloud projects add-iam-policy-binding seu-projeto-gcp \
  --member="serviceAccount:assistente-api@seu-projeto-gcp.iam.gserviceaccount.com" \
  --role="roles/firestore.user"

gcloud projects add-iam-policy-binding seu-projeto-gcp \
  --member="serviceAccount:assistente-api@seu-projeto-gcp.iam.gserviceaccount.com" \
  --role="roles/redis.editor"

gcloud projects add-iam-policy-binding seu-projeto-gcp \
  --member="serviceAccount:assistente-api@seu-projeto-gcp.iam.gserviceaccount.com" \
  --role="roles/secretmanager.secretAccessor"

gcloud projects add-iam-policy-binding seu-projeto-gcp \
  --member="serviceAccount:assistente-api@seu-projeto-gcp.iam.gserviceaccount.com" \
  --role="roles/cloudsql.client"

gcloud projects add-iam-policy-binding seu-projeto-gcp \
  --member="serviceAccount:assistente-api@seu-projeto-gcp.iam.gserviceaccount.com" \
  --role="roles/cloudtasks.enqueuer"

gcloud projects add-iam-policy-binding seu-projeto-gcp \
  --member="serviceAccount:assistente-api@seu-projeto-gcp.iam.gserviceaccount.com" \
  --role="roles/pubsub.publisher"

gcloud projects add-iam-policy-binding seu-projeto-gcp \
  --member="serviceAccount:assistente-api@seu-projeto-gcp.iam.gserviceaccount.com" \
  --role="roles/logging.logWriter"

gcloud projects add-iam-policy-binding seu-projeto-gcp \
  --member="serviceAccount:assistente-api@seu-projeto-gcp.iam.gserviceaccount.com" \
  --role="roles/monitoring.metricWriter"
```

### 3.2 Service Account para Terraform

```bash
# Criar service account para IaC
gcloud iam service-accounts create terraform \
  --display-name="Terraform Service Account"

# Atribuir roles necessárias
gcloud projects add-iam-policy-binding seu-projeto-gcp \
  --member="serviceAccount:terraform@seu-projeto-gcp.iam.gserviceaccount.com" \
  --role="roles/editor"

# Gerar chave
gcloud iam service-accounts keys create terraform-key.json \
  --iam-account=terraform@seu-projeto-gcp.iam.gserviceaccount.com

# Adicionar ao .gitignore
echo "terraform-key.json" >> .gitignore
```

---

## 4. Configurar Artifact Registry

```bash
# Criar repositório Docker
gcloud artifacts repositories create assistente-registry \
  --repository-format=docker \
  --location=us-central1 \
  --description="Docker repository for BV Assistente"

# Configurar Docker para autenticar no Artifact Registry
gcloud auth configure-docker us-central1-docker.pkg.dev
```

---

## 5. Configurar Secret Manager

```bash
# Criar secrets para credenciais de integração

# Jira OAuth
gcloud secrets create jira-oauth-client-id \
  --data-file=-

gcloud secrets create jira-oauth-client-secret \
  --data-file=-

# Confluence API Token
gcloud secrets create confluence-api-token \
  --data-file=-

# GitHub Personal Token
gcloud secrets create github-personal-token \
  --data-file=-

# Database Password (se usar Cloud SQL)
gcloud secrets create database-password \
  --data-file=-

# Redis Password (se usar autenticação)
gcloud secrets create redis-password \
  --data-file=-

# Dar permissão ao service account acessar secrets
gcloud secrets add-iam-policy-binding jira-oauth-client-id \
  --member="serviceAccount:assistente-api@seu-projeto-gcp.iam.gserviceaccount.com" \
  --role="roles/secretmanager.secretAccessor"

# Repetir para outros secrets...
```

---

## 6. Provisionar Infraestrutura com Terraform

### 6.1 Inicializar Terraform

```bash
cd infrastructure/terraform

# Criar arquivo terraform.tfvars
cat > terraform.tfvars << EOF
project_id = "seu-projeto-gcp"
region      = "us-central1"
environment = "dev"

# Imagem a usar (será atualizada no deployment)
api_image = "us-central1-docker.pkg.dev/seu-projeto-gcp/assistente-registry/api:latest"
EOF

# Inicializar backend
terraform init -backend-config="bucket=seu-projeto-gcp-terraform-state"

# Verificar plano
terraform plan

# Aplicar
terraform apply
```

### 6.2 Estrutura Terraform Básica

```hcl
# variables.tf
variable "project_id" {
  type = string
}

variable "region" {
  type    = string
  default = "us-central1"
}

variable "environment" {
  type = string
}

variable "api_image" {
  type = string
}

# main.tf
provider "google" {
  project = var.project_id
  region  = var.region
}

terraform {
  backend "gcs" {
    bucket = "seu-projeto-gcp-terraform-state"
    prefix = "assistente"
  }
}

# cloud-run.tf
resource "google_cloud_run_service" "api" {
  name     = "bv-assistente-api"
  location = var.region
  # ... configuração
}

# firestore.tf
resource "google_firestore_database" "database" {
  # ... configuração
}

# etc...
```

---

## 7. Build e Push da Imagem Docker

```bash
# Build da imagem
docker build -t us-central1-docker.pkg.dev/seu-projeto-gcp/assistente-registry/api:v1.0.0 .

# Push para Artifact Registry
docker push us-central1-docker.pkg.dev/seu-projeto-gcp/assistente-registry/api:v1.0.0

# Atualizar referência no Terraform
terraform apply -var="api_image=us-central1-docker.pkg.dev/seu-projeto-gcp/assistente-registry/api:v1.0.0"
```

---

## 8. Configurar Cloud Build CI/CD

### 8.1 Criar arquivo cloudbuild.yaml

```yaml
steps:
  # Build da imagem
  - name: 'gcr.io/cloud-builders/docker'
    args: ['build', '-t', 'us-central1-docker.pkg.dev/$PROJECT_ID/assistente-registry/api:$SHORT_SHA', '.']

  # Push para Artifact Registry
  - name: 'gcr.io/cloud-builders/docker'
    args: ['push', 'us-central1-docker.pkg.dev/$PROJECT_ID/assistente-registry/api:$SHORT_SHA']

  # Deploy para Cloud Run
  - name: 'gcr.io/cloud-builders/gke-deploy'
    args:
      - 'run'
      - '--filename=infrastructure/kubernetes/'
      - '--image=us-central1-docker.pkg.dev/$PROJECT_ID/assistente-registry/api:$SHORT_SHA'
      - '--location=us-central1'
      - '--output=output'

  # Terraform Apply (opcional, se usar IaC)
  - name: 'hashicorp/terraform:latest'
    entrypoint: 'bash'
    args:
      - '-c'
      - |
        cd infrastructure/terraform
        terraform init
        terraform plan -var-file=production.tfvars
        terraform apply -auto-approve -var-file=production.tfvars

images:
  - 'us-central1-docker.pkg.dev/$PROJECT_ID/assistente-registry/api:$SHORT_SHA'

options:
  machineType: 'N1_HIGHCPU_8'
  logging: CLOUD_LOGGING_ONLY
```

### 8.2 Ativar Cloud Build Trigger

```bash
# Conectar repositório GitHub
gcloud builds connect --repository-name=bk-assistente --repository-owner=seu-github-user

# Criar trigger para branch main
gcloud builds triggers create github \
  --name=assistente-main-deploy \
  --repo-name=bk-assistente \
  --repo-owner=seu-github-user \
  --branch-pattern="^main$" \
  --build-config=cloudbuild.yaml \
  --service-account=projects/seu-projeto-gcp/serviceAccounts/cloud-builds@seu-projeto-gcp.iam.gserviceaccount.com
```

---

## 9. Configurar Firestore

### 9.1 Criar Database (via Console ou Terraform)

```bash
# Via gcloud
gcloud firestore databases create --location=us-central1 --type=firestore-native
```

### 9.2 Estrutura de Collections

```
firestore/
├── executions/
│   ├── {executionId}/
│   │   ├── skillId: string
│   │   ├── userId: string
│   │   ├── status: string
│   │   ├── createdAt: timestamp
│   │   ├── result: object
│   │   └── approvals/
│   │       └── {approvalId}/
│   │           ├── status: string
│   │           ├── approverUserId: string
│   │           ├── decision: string
│   │           └── createdAt: timestamp
│
├── approvals/
│   ├── {approvalId}/
│   │   ├── executionId: string
│   │   ├── proposal: object
│   │   ├── status: string
│   │   ├── deadline: timestamp
│   │   ├── createdAt: timestamp
│   │   └── decisions/ (sub-collection)
│
└── audit-logs/
    ├── {logId}/
    │   ├── action: string
    │   ├── actor: string
    │   ├── resource: string
    │   ├── changes: object
    │   └── timestamp: timestamp
```

---

## 10. Configurar Redis (Memorystore)

```bash
# Criar instância Redis
gcloud redis instances create bv-assistente-cache \
  --size=2 \
  --region=us-central1 \
  --redis-version=7.0

# Obter IP interno
gcloud redis instances describe bv-assistente-cache \
  --region=us-central1 \
  --format='get(host)'
```

---

## 11. Configurar Cloud SQL (Opcional)

```bash
# Criar instância PostgreSQL
gcloud sql instances create bv-assistente-db \
  --database-version=POSTGRES_15 \
  --tier=db-custom-2-8192 \
  --region=us-central1

# Criar database
gcloud sql databases create assistente_db \
  --instance=bv-assistente-db

# Criar usuário
gcloud sql users create dbuser \
  --instance=bv-assistente-db \
  --password

# Aplicar migrations (via Cloud Shell ou local)
psql "postgresql://dbuser@IP:5432/assistente_db" < migrations/001_initial.sql
```

---

## 12. Monitoramento & Logging

```bash
# Visualizar logs em tempo real
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=bv-assistente-api" \
  --limit 50 \
  --format json

# Criar alerta de erro
gcloud alpha monitoring policies create \
  --notification-channels=<CHANNEL_ID> \
  --alert-strategy='{"auto_close":"1800s"}' \
  --condition-display-name="Error Rate > 1%" \
  --condition-threshold-filter='resource.type="cloud_run_revision" AND metric.type="run.googleapis.com/request_count" AND resource.labels.service_name="bv-assistente-api"'
```

---

## 13. Checklist de Deployment

- [ ] APIs GCP habilitadas
- [ ] Service accounts criados
- [ ] Secrets Manager configurado
- [ ] Artifact Registry pronto
- [ ] Terraform initialized e plan aprovado
- [ ] Firestore database criado
- [ ] Redis instance rodando
- [ ] Cloud SQL instance criado (se necessário)
- [ ] Docker image buildada e pushed
- [ ] Cloud Run service deployado
- [ ] Cloud Build trigger ativo
- [ ] Monitoramento e alertas configurados
- [ ] Testes E2E executados em produção
- [ ] Health checks validados

---

## 14. Troubleshooting

### Cloud Run não inicia

```bash
# Ver logs
gcloud run logs read bv-assistente-api --region=us-central1

# Verificar permissões do service account
gcloud projects get-iam-policy seu-projeto-gcp \
  --flatten="bindings[].members" \
  --filter="bindings.members:assistente-api@"
```

### Conexão com Firestore falha

```bash
# Testar conectividade
gcloud firestore documents list --collection-id=executions

# Verificar quota e custos
gcloud monitoring metrics-descriptors list --filter="metric.type:*firestore*"
```

### Redis evictions

```bash
# Aumentar tamanho da instância
gcloud redis instances update bv-assistente-cache \
  --size=4 \
  --region=us-central1
```

---

## 15. Limpeza & Cost Optimization

```bash
# Listar recursos por custo estimado
gcloud billing projects describe seu-projeto-gcp

# Deletar recursos não utilizados
gcloud redis instances delete bv-assistente-cache --region=us-central1
gcloud sql instances delete bv-assistente-db
gcloud run services delete bv-assistente-api --region=us-central1

# Verificar quotas e limites
gcloud compute project-info describe --project=seu-projeto-gcp
```

---

**Última atualização:** 2026-06-26  
**Responsável:** Arquitetura & DevOps
