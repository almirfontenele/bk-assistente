# ✅ GCP Implementation Checklist

Este documento fornece um guia passo-a-passo para implementar a arquitetura no Google Cloud Platform.

---

## Fase 1: Preparação (1-2 dias)

### 1.1 Configuração Inicial GCP

- [ ] Conta GCP criada e projeto inicializado
- [ ] CLI `gcloud` instalado e configurado
- [ ] Terraform >= 1.0 instalado
- [ ] Docker Desktop instalado e rodando
- [ ] Permissões de proprietário do projeto confirmadas

**Comandos:**
```bash
gcloud config set project seu-projeto-gcp
gcloud auth application-default login
gcloud --version
terraform --version
docker --version
```

### 1.2 Criar Bucket para Terraform State

- [ ] GCS bucket criado para armazenar terraform state
- [ ] Versionamento habilitado
- [ ] Acesso restrito ao projeto

**Comando:**
```bash
gsutil mb gs://seu-projeto-gcp-terraform-state
gsutil versioning set on gs://seu-projeto-gcp-terraform-state
```

### 1.3 Configurar Artifact Registry

- [ ] Artifact Registry criado (região: us-central1)
- [ ] Docker autenticação configurada
- [ ] Permissões de push/pull validadas

**Comandos:**
```bash
gcloud artifacts repositories create assistente-registry \
  --repository-format=docker \
  --location=us-central1

gcloud auth configure-docker us-central1-docker.pkg.dev
```

---

## Fase 2: Infraestrutura Base (2-3 dias)

### 2.1 Preparar Terraform

- [ ] Clonar repositório
- [ ] Copiar `terraform.tfvars.example` para `terraform.tfvars`
- [ ] Preencher valores reais em `terraform.tfvars`
- [ ] Adicionar `terraform.tfvars` ao `.gitignore`

```bash
cd infrastructure/terraform
cp terraform.tfvars.example terraform.tfvars
# Editar terraform.tfvars com valores reais
echo "terraform.tfvars" >> ../../.gitignore
```

### 2.2 Criar Secrets no Secret Manager

- [ ] `jira-oauth-client-id` criado
- [ ] `jira-oauth-client-secret` criado
- [ ] `confluence-api-token` criado
- [ ] `github-personal-token` criado
- [ ] Permissões atribuídas ao service account

**Comando exemplo:**
```bash
echo -n "seu-valor-secreto" | gcloud secrets create jira-oauth-client-id --data-file=-
```

### 2.3 Habilitar APIs GCP

- [ ] Cloud Run API habilitada
- [ ] Firestore API habilitada
- [ ] Redis API habilitada
- [ ] Logging API habilitada
- [ ] Monitoring API habilitada
- [ ] Secret Manager API habilitada

**Comando:**
```bash
gcloud services enable \
  run.googleapis.com \
  firestore.googleapis.com \
  redis.googleapis.com \
  logging.googleapis.com \
  monitoring.googleapis.com \
  secretmanager.googleapis.com
```

### 2.4 Deploy Infraestrutura com Terraform

- [ ] `terraform init` executado
- [ ] `terraform plan` revisado
- [ ] `terraform apply` executado com sucesso
- [ ] Outputs capturados (URLs, IPs, etc)

```bash
terraform init -backend-config="bucket=seu-projeto-gcp-terraform-state"
terraform plan -out=tfplan
terraform apply tfplan
```

**Validar:**
- [ ] Cloud Run service criado
- [ ] Firestore database ativo
- [ ] Redis instance rodando
- [ ] Secrets no Secret Manager

---

## Fase 3: Aplicação Backend (3-4 dias)

### 3.1 Configurar Projeto Node.js

- [ ] package.json com dependências instaladas
- [ ] Configuração de variáveis de ambiente
- [ ] Scripts de build e test definidos
- [ ] TypeScript compilando sem erros

```bash
npm install
npm run build
npm test
```

### 3.2 Implementar Adapters

- [ ] Adapter Jira (leitura/escrita)
- [ ] Adapter Confluence (busca)
- [ ] Adapter GitHub (leitura de catálogo)
- [ ] Approval Manager (Firestore)

**Testes:**
```bash
npm run test:unit -- adapters/
```

### 3.3 Implementar Skills Base

- [ ] Skill Base Class definida
- [ ] Orchestrator implementado
- [ ] Execution Context configurado
- [ ] Logging centralizado com Cloud Logging

**Testes:**
```bash
npm run test:unit -- core/
```

### 3.4 Implementar Skill: Engenharia BV

- [ ] Analyzer implementado
- [ ] Proposal Generator implementado
- [ ] SDD Template definido
- [ ] Validações implementadas

**Testes:**
```bash
npm run test:unit -- skills/engineering-bv/
npm run test:integration
```

### 3.5 Build e Push de Docker Image

- [ ] Dockerfile validado
- [ ] Health check respondendo
- [ ] Image buildada localmente com sucesso

```bash
docker build -t us-central1-docker.pkg.dev/seu-projeto-gcp/assistente-registry/api:v1.0.0 .
docker run --rm -p 3000:3000 us-central1-docker.pkg.dev/seu-projeto-gcp/assistente-registry/api:v1.0.0
# Testar health check em outra terminal
curl http://localhost:3000/health
```

- [ ] Image pushed para Artifact Registry

```bash
docker push us-central1-docker.pkg.dev/seu-projeto-gcp/assistente-registry/api:v1.0.0
```

### 3.6 Deploy Inicial em Dev

- [ ] Atualizar Terraform com imagem correta
- [ ] Deploy para Cloud Run Dev

```bash
terraform apply -var="api_image=us-central1-docker.pkg.dev/seu-projeto-gcp/assistente-registry/api:v1.0.0"
```

- [ ] Health check acessível
- [ ] Logs aparecendo em Cloud Logging
- [ ] Métricas em Cloud Monitoring

**Validar:**
```bash
# Obter URL do Cloud Run
gcloud run services describe bv-assistente-api --region us-central1

# Testar endpoint
curl https://<URL>/health
```

---

## Fase 4: Frontend & Dashboard (2-3 dias)

### 4.1 Implementar Frontend de Aprovação

- [ ] React app criado
- [ ] Componentes de dashboard criados
- [ ] Integração com Firestore listeners
- [ ] Autenticação Firebase Authentication

### 4.2 Deploy Frontend

- [ ] Build da aplicação React
- [ ] Deploy em Firebase Hosting

```bash
npm run build
firebase deploy
```

---

## Fase 5: CI/CD (1-2 dias)

### 5.1 Configurar Cloud Build

- [ ] `cloudbuild.yaml` criado
- [ ] Conectar repositório GitHub ao Cloud Build
- [ ] Criar build trigger para branch `develop`
- [ ] Criar build trigger para branch `main` (com aprovação manual)

```bash
gcloud builds submit --config=cloudbuild.yaml
```

### 5.2 Configurar Notificações

- [ ] Slack webhook configurado (opcional)
- [ ] Cloud Build notifications ativas
- [ ] Email notifications para erros

### 5.3 Validar Pipeline

- [ ] Push em develop e verificar build automático
- [ ] Build bem-sucedido e deploy em dev
- [ ] Testes rodando corretamente
- [ ] Security scan (Trivy) passando

---

## Fase 6: Monitoramento & Operações (1-2 dias)

### 6.1 Configurar Cloud Monitoring

- [ ] Dashboard criado em Cloud Monitoring
- [ ] Métricas principais definidas:
  - [ ] Latência P50, P95, P99
  - [ ] Taxa de erro
  - [ ] Execuções de skills por hora
  - [ ] Taxa de aprovação
  - [ ] Utilização de recurso

### 6.2 Configurar Alertas

- [ ] Alert: Latência P99 > 5s
- [ ] Alert: Taxa de erro > 1%
- [ ] Alert: Firestore quota > 80%
- [ ] Alert: Redis memory > 80%
- [ ] Alert: Cloud Run unhealthy

```bash
gcloud alpha monitoring policies create \
  --notification-channels=<CHANNEL_ID> \
  --alert-strategy='{"auto_close":"1800s"}'
```

### 6.3 Configurar Logging

- [ ] Cloud Logging queries salvas
- [ ] Log sinks para arquivamento em Cloud Storage
- [ ] Retention policy configurada (30 dias padrão)

### 6.4 Backup & Disaster Recovery

- [ ] Firestore backups automáticos configurados
- [ ] Cloud SQL backups configurados (se usado)
- [ ] Plano de recuperação documentado
- [ ] RTO/RPO validados

---

## Fase 7: Testes & Validação (2-3 dias)

### 7.1 Testes Funcionais

- [ ] Requisição simples de skill completa (happy path)
- [ ] Fluxo de aprovação testado
- [ ] Criação de subtarefas no Jira validada
- [ ] Buscas em Confluence funcionando
- [ ] Leitura de catálogo GitHub OK

### 7.2 Testes de Performance

- [ ] Load test com 10 requisições simultâneas
- [ ] Latência aceitável (< 5s P99)
- [ ] Sem timeouts ou erros
- [ ] Monitoramento capturando métricas

```bash
npm run test:load
```

### 7.3 Testes de Segurança

- [ ] JWT validation funcionando
- [ ] RBAC enforcement validado
- [ ] Secrets Manager acesso restrito
- [ ] Network policies aplicadas
- [ ] Scan de vulnerabilidades passou

### 7.4 Testes E2E

- [ ] Cenário completo: Jira → Análise → Aprovação → Criação
- [ ] Tratamento de erro robusto
- [ ] Rollback automático se necessário
- [ ] Auditoria logged corretamente

```bash
npm run test:e2e
```

---

## Fase 8: Documentação & Handoff (1 dia)

- [ ] README.md completo
- [ ] Runbooks para operações criados
- [ ] Guia de troubleshooting escrito
- [ ] Treinamento da equipe de operações
- [ ] Conhecimento transferido para suporte

---

## Checklist de Go-Live

- [ ] Todas as fases completadas
- [ ] Testes passando 100%
- [ ] Performance benchmarks atingidos
- [ ] SLA configurado (99.5% uptime target)
- [ ] On-call rotation definida
- [ ] Playbook de incidentes documentado
- [ ] Rollback procedure testado

---

## Estimativa de Timeline

| Fase | Duração | Responsável |
|------|---------|-------------|
| Preparação | 1-2 dias | DevOps / Infra |
| Infraestrutura | 2-3 dias | DevOps / Infra |
| Backend | 3-4 dias | Backend / IA |
| Frontend | 2-3 dias | Frontend |
| CI/CD | 1-2 dias | DevOps |
| Monitoramento | 1-2 dias | DevOps / SRE |
| Testes | 2-3 dias | QA / Testing |
| Documentação | 1 dia | Arquitetura / Docs |
| **Total** | **13-20 dias** | **Multi-time** |

---

## Recursos & Links

- [Google Cloud Run Documentation](https://cloud.google.com/run/docs)
- [Firestore Documentation](https://firebase.google.com/docs/firestore)
- [Memorystore Documentation](https://cloud.google.com/memorystore/docs)
- [Cloud Build Documentation](https://cloud.google.com/build/docs)
- [GCP Setup Guide](./gcp-setup.md)
- [Architecture Document](./architecture.md)

---

## Suporte & Contato

- **Slack:** #engineering-bv
- **Oncall:** Rotação definida em RUNBOOKS.md
- **Escalation:** Arquitetura BV & SRE Team

---

**Última atualização:** 2026-06-26  
**Versão:** 1.0
