# 🏗️ Arquitetura do Assistente de IA para Desenvolvedores

## 1. Visão Geral da Arquitetura

```
┌─────────────────────────────────────────────────────────────────┐
│                          CAMADA DE API                          │
│                    (REST/GraphQL Gateway)                       │
└──────────────────────────────────┬──────────────────────────────┘
                                   │
┌──────────────────────────────────▼──────────────────────────────┐
│                      ORQUESTRADOR DE SKILLS                     │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │  • Roteamento de requisições                            │  │
│  │  • Gerenciamento de estado                              │  │
│  │  • Validação de permissões                              │  │
│  │  • Logging e auditoria                                  │  │
│  └──────────────────────────────────────────────────────────┘  │
└──────────────────────────────────┬──────────────────────────────┘
                                   │
        ┌──────────────────────────┼──────────────────────────┐
        │                          │                          │
        ▼                          ▼                          ▼
  ┌──────────────┐         ┌──────────────┐         ┌──────────────┐
  │  SKILL:      │         │  SKILL:      │         │  SKILL:      │
  │ Engenharia   │         │ Pré-Dev      │         │ Futura       │
  │     BV       │         │ (Pipeline)   │         │  Skill N     │
  └──────────────┘         └──────────────┘         └──────────────┘
        │                          │                          │
        └──────────────────────────┼──────────────────────────┘
                                   │
        ┌──────────────────────────┼──────────────────────────┐
        │                          │                          │
        ▼                          ▼                          ▼
  ┌──────────────┐         ┌──────────────┐         ┌──────────────┐
  │  JIRA        │         │ CONFLUENCE   │         │  GITHUB      │
  │ Adapter      │         │ Adapter      │         │  Adapter     │
  └──────────────┘         └──────────────┘         └──────────────┘
        │                          │                          │
        ▼                          ▼                          ▼
   JIRA API              Confluence API          GitHub API / Git
```

## 2. Componentes Principais

### 2.1 Orquestrador de Skills (`Orchestrator`)

**Responsabilidade:** Gerenciar o fluxo de execução, roteamento e estados das skills.

```
- Receber requisição
- Validar entrada e permissões
- Chamar skill apropriada
- Gerenciar human-in-the-loop
- Registrar auditoria
- Retornar resultado
```

**Interfaces:**
```typescript
interface OrchestratorRequest {
  skillId: string;
  userId: string;
  contextData: Record<string, unknown>;
  metadata?: {
    jiraKey?: string;
    sourceBranch?: string;
    approverGroupId?: string;
  };
}

interface OrchestratorResponse {
  executionId: string;
  skillId: string;
  status: 'pending_approval' | 'approved' | 'rejected' | 'completed' | 'error';
  result: unknown;
  requiresApproval: boolean;
  approvalToken?: string;
}
```

---

### 2.2 Skill Base Class

**Responsabilidade:** Definir contrato padrão para todas as skills.

```typescript
abstract class BaseSkill {
  abstract getId(): string;
  abstract getName(): string;
  abstract getDescription(): string;
  
  abstract validate(input: unknown): Promise<ValidationResult>;
  abstract execute(input: unknown, context: ExecutionContext): Promise<SkillResult>;
  
  async runWithAudit(input: unknown, context: ExecutionContext): Promise<SkillResult> {
    // Logging, validação e execução com auditoria
  }
}
```

---

### 2.3 Skill: Engenharia BV

**Responsabilidade:** Refinar histórias técnicas seguindo padrões do BV.

```
ENTRADA: Jira Issue ID
    │
    ├─► [Fetch] Jira Issue (história-alvo)
    ├─► [Fetch] Jira Examples (histórias de referência)
    ├─► [Fetch] Confluence (padrões de arquitetura)
    ├─► [Fetch] GitHub (skills catalog YAML)
    │
    ├─► [AI Analysis] Análise contextual com grounding
    │   ├─ Mapear requisitos técnicos
    │   ├─ Validar contra padrões BV
    │   ├─ Identificar componentes reutilizáveis
    │   └─ Gerar subtarefas padronizadas (SDD)
    │
    ├─► [Validation] Human-in-the-Loop
    │   ├─ Apresentar proposição ao desenvolvedor
    │   ├─ Aguardar aprovação explícita
    │   └─ Registrar decisão
    │
    └─► [Write] Jira (criar subtarefas se aprovado)
        └─ Criar issues com tipo "SDD"
```

**Atributos:**
- `id`: `engineering-bv`
- `requiredApprovals`: `true`
- `integrationsNeeded`: `[jira, confluence, github]`
- `maxExecutionTime`: `5min`

---

### 2.4 Adapter: Jira

**Responsabilidade:** Abstração de comunicação com Jira.

```typescript
interface JiraAdapter {
  // Leitura
  getIssue(issueKey: string): Promise<Issue>;
  searchIssues(jql: string, limit?: number): Promise<Issue[]>;
  getIssueType(typeName: string): Promise<IssueType>;
  getCustomFields(projectKey: string): Promise<CustomField[]>;
  
  // Escrita
  createIssue(issue: IssueInput): Promise<Issue>;
  createIssues(issues: IssueInput[]): Promise<Issue[]>;
  linkIssues(parentKey: string, childKey: string): Promise<void>;
  transitionIssue(issueKey: string, transitionId: string, body?: unknown): Promise<void>;
  
  // Validação
  validateIssueInput(input: IssueInput): ValidationResult;
}
```

**Autenticação:** OAuth 2.0 ou API Token (baseado em configuração)

---

### 2.5 Adapter: Confluence

**Responsabilidade:** Abstração de busca e recuperação de conhecimento.

```typescript
interface ConfluenceAdapter {
  // Busca
  searchPages(query: string, limit?: number): Promise<Page[]>;
  getPageById(pageId: string): Promise<Page>;
  getPagesByLabel(labels: string[]): Promise<Page[]>;
  getContentTree(spaceKey: string): Promise<ContentNode[]>;
  
  // Grounding
  getArchitecturePatterns(keyword?: string): Promise<ArchitecturePattern[]>;
  getBusinessRules(domain?: string): Promise<BusinessRule[]>;
}
```

**Estratégia de Caching:**
- Cache em memória com TTL de 1 hora
- Invalidação por padrão (ex: mudança em página)

---

### 2.6 Adapter: GitHub

**Responsabilidade:** Integração com repositório de skills e catálogos.

```typescript
interface GitHubAdapter {
  // Repositório
  getRawFile(owner: string, repo: string, branch: string, path: string): Promise<string>;
  getFileTree(owner: string, repo: string, branch: string, path?: string): Promise<FileNode[]>;
  
  // Catálogo de Skills
  getSkillsCatalog(branch?: string): Promise<SkillsCatalog>;
  parseYamlCatalog(content: string): SkillsCatalog;
}
```

---

### 2.7 Componente: Human-in-the-Loop

**Responsabilidade:** Gerenciar aprovações humanas obrigatórias.

```typescript
interface ApprovalManager {
  // Criar requisição de aprovação
  createApprovalRequest(
    executionId: string,
    proposal: ProposedOutput,
    assigneeGroupId: string,
    deadline?: Date
  ): Promise<ApprovalRequest>;
  
  // Recuperar status
  getApprovalStatus(approvalId: string): Promise<ApprovalStatus>;
  
  // Processar decisão
  approve(approvalId: string, approverUserId: string, notes?: string): Promise<void>;
  reject(approvalId: string, approverUserId: string, reason: string): Promise<void>;
  
  // Auditoria
  getApprovalHistory(executionId: string): Promise<ApprovalEvent[]>;
}
```

**Implementação:**
- Interface Web/Dashboard
- Notificações via Slack (opcional)
- Timeout configurável

---

## 3. Fluxo de Execução: Skill Engenharia BV

### 3.1 Diagrama de Sequência

```
Developer          Orchestrator       SkillEngBV         Adapters           Approvers
    │                   │                   │                │                   │
    │──[Submit Issue]──►│                   │                │                   │
    │                   │──[Validate]──────►│                │                   │
    │                   │                   │                │                   │
    │                   │                   │──[Fetch]──────►│                   │
    │                   │                   │                │ (Jira, Conf, GH) │
    │                   │                   │◄─[Data]────────│                   │
    │                   │                   │                │                   │
    │                   │                   │──[AI Analysis]─┤                   │
    │                   │                   │ (Generate SDD) │                   │
    │                   │                   │                │                   │
    │                   │◄─[Proposal]───────│                │                   │
    │                   │                   │                │                   │
    │                   │──[Create Approval Request]────────────────────────►│
    │                   │                                                    │
    │                   │                    [Approver Reviews Proposal]   │
    │                   │                                                    │
    │                   │◄─[Approval Decision]─────────────────────────────│
    │                   │                   │                │                   │
    │                   │──[Write]─────────────────────────►│                   │
    │                   │                   │                │ (Create Issues)  │
    │                   │                   │◄─[Confirmation]│                   │
    │                   │                   │                │                   │
    │◄─[Success + IDs]─┤                   │                │                   │
```

### 3.2 Estados de Execução

```
INITIATED
    │
    ├─► VALIDATING
    │       │
    │       ├─► VALIDATION_SUCCESS
    │       │       │
    │       │       └─► FETCHING_DATA
    │       │               │
    │       │               └─► ANALYZING
    │       │                   │
    │       │                   └─► PENDING_APPROVAL ◄──────┐
    │       │                       │                        │
    │       │                       ├─► APPROVED ────────────┤─► EXECUTING
    │       │                       │                        │   │
    │       │                       └─► REJECTED ────────────┴─► COMPLETED (FAILED)
    │       │
    │       └─► VALIDATION_FAILED
    │
    └─► ERROR
```

---

## 4. Estrutura de Dados

### 4.1 Modelo: Proposta de Subtarefas (SDD)

```yaml
proposal:
  id: "exec-uuid-timestamp"
  issueKey: "PROJ-123"
  skillId: "engineering-bv"
  createdAt: "2026-06-26T10:30:00Z"
  
  analysis:
    summary: "Refinamento técnico da issue PROJ-123"
    technicalComponents:
      - componentId: "payment-processor"
        componentName: "Payment Processor Service"
        responsibility: "Processamento de pagamentos via API externa"
        integrations:
          - "notification-service"
          - "audit-logger"
        
    riskAnalysis:
      level: "medium"
      concerns:
        - "Integração com API externa de pagamento"
        - "Tratamento de concorrência em pagamentos duplos"
    
  proposedSubtasks:
    - subtaskId: "1"
      title: "[SDD] Payment Processor - Especificação de Design"
      type: "SDD"
      description: "..."
      acceptanceCriteria:
        - "Diagrama de componentes revisado"
        - "Matriz RACI definida"
        - "..."
      estimatedPoints: 5
      relatedComponents:
        - "notification-service"
        - "audit-logger"
    
    - subtaskId: "2"
      title: "[SPIKE] Investigar timeout behavior na API de pagamento"
      type: "SPIKE"
      description: "..."
      estimatedPoints: 3
    
    - subtaskId: "3"
      title: "Implementar Payment Processor Service"
      type: "TASK"
      description: "..."
      estimatedPoints: 13
      blockedBy:
        - subtaskId: "1"
        - subtaskId: "2"

  groundingReferences:
    - source: "confluence"
      title: "Padrão de Serviços de Pagamento - BV"
      url: "https://confluence.bv/..."
      relevantSections: ["Tratamento de Erros", "Retry Policy"]
    
    - source: "github"
      title: "Catálogo de Skills - Payment Module"
      url: "https://github.bv/..."
      applicableComponents: ["payment-processor"]
  
  approvalStatus: "pending"
  approvalToken: "approval-token-uuid"
```

---

## 5. Integração com Ecossistema da Esteira

```
┌────────────────────────────────────────────────────────────────┐
│                                                                │
│  1. PM Skill (Assistente PM)                                 │
│     └─► Cria épico/história base (PROJ-123)                 │
│                                                                │
│         │                                                      │
│         ▼                                                      │
│                                                                │
│  2. Tech Refinement Skill (ESTE PROJETO)                     │
│     └─► Lê PROJ-123                                          │
│     └─► Busca padrões (Confluence + GitHub)                  │
│     └─► Gera subtarefas detalhadas (SDD)                     │
│     └─► Aguarda aprovação                                    │
│     └─► Cria subtarefas no Jira                              │
│                                                                │
│         │                                                      │
│         ▼                                                      │
│                                                                │
│  3. Pre-Development Skill (Futuro)                           │
│     └─► Lê subtarefas bem estruturadas                       │
│     └─► Gera ambiente inicial + código boilerplate           │
│     └─► Pronto para os devs começarem                        │
│                                                                │
│         │                                                      │
│         ▼                                                      │
│                                                                │
│  4. Desenvolvimento Manual (Equipe)                          │
│     └─► Implementa com base nas subtarefas                   │
│     └─► Usa código boilerplate como ponto de partida         │
│                                                                │
└────────────────────────────────────────────────────────────────┘
```

---

## 6. Padrões de Engenharia

### 6.1 Design Patterns

- **Strategy Pattern:** Diferentes implementations de skills
- **Adapter Pattern:** Integração com Jira, Confluence, GitHub
- **Template Method:** FluxoBase para skills
- **Observer Pattern:** Notificações de aprovação
- **Factory Pattern:** Criação de skills dinamicamente

### 6.2 Segurança

```
┌─────────────────────────────────────────────┐
│         CAMADA DE SEGURANÇA                 │
├─────────────────────────────────────────────┤
│ • Autenticação (OAuth 2.0 / OIDC)          │
│ • Autorização (RBAC por skill)              │
│ • Validação de entrada (schema validation)  │
│ • Rate limiting (por usuário/skill)         │
│ • Auditoria completa (logging)              │
│ • Criptografia de dados sensíveis           │
│ • Secrets management (HashiCorp Vault)      │
└─────────────────────────────────────────────┘
```

**Fluxo de Autenticação:**
1. Usuário autentica via SSO corporativo
2. Token JWT com claims de grupo/permissões
3. Cada chamada de API valida token
4. Cada skill valida se usuário tem permissão

---

### 6.3 Confiabilidade

- **Circuit Breaker:** Para chamadas a APIs externas
- **Retry Logic:** Com backoff exponencial
- **Timeout:** Configurável por skill
- **Fallback:** Estratégias alternativas se recursos falham
- **Health Checks:** Monitoramento de adapters

---

## 7. Stack Tecnológico - Google Cloud Platform

### Arquitetura GCP

```
┌─────────────────────────────────────────────────────────────┐
│                   CAMADA DE APRESENTAÇÃO                    │
│  ┌──────────────┐         ┌──────────────┐                  │
│  │   Cloud CDN  │         │  Cloud Load  │                  │
│  │              │         │  Balancer    │                  │
│  └──────────────┘         └──────────────┘                  │
└────────────────┬──────────────────────────┬──────────────────┘
                 │                          │
         ┌───────▼──────────┐       ┌───────▼──────────┐
         │   Cloud Run      │       │  Cloud Functions │
         │  (API Backend)   │       │  (Webhooks)      │
         └───────┬──────────┘       └───────┬──────────┘
                 │                          │
    ┌────────────┼──────────────┬───────────┴────────┐
    │            │              │                    │
    ▼            ▼              ▼                    ▼
┌────────┐ ┌──────────┐ ┌────────────┐      ┌────────────┐
│Firestore│ │Memorystore│ │ Cloud SQL  │      │Cloud Storage│
│(NoSQL)  │ │  (Redis)  │ │(PostgreSQL)│      │  (YAML)     │
└────────┘ └──────────┘ └────────────┘      └────────────┘
    │            │              │                    │
    └────────────┼──────────────┼────────────────────┘
                 │
         ┌───────▼──────────┐
         │  Cloud Logging   │
         │  Cloud Monitoring│
         │  Cloud Trace     │
         └──────────────────┘
```

### Backend - Cloud Run + Cloud Functions

| Componente | Serviço GCP | Justificativa |
|-----------|-----------|---------------|
| **Runtime** | Node.js 20 (Container) | Tipagem TypeScript, suporte nativo GCP |
| **Framework** | NestJS + Express | Arquitetura robusta, fácil containerização |
| **Deployment** | Cloud Run | Serverless, auto-scaling, pagamento por requisição |
| **API Gateway** | Cloud Endpoints | API management, autenticação, rate limiting |
| **Webhooks** | Cloud Functions | Integração com eventos (Jira, GitHub) |

### Persistência

| Tipo | Serviço GCP | Uso |
|------|-----------|-----|
| **NoSQL** | Cloud Firestore | Execuções, aprovações, histórico (natureza flexível) |
| **SQL** | Cloud SQL (PostgreSQL) | Alternativa estruturada se necessário |
| **Cache** | Memorystore (Redis) | Dados Confluence, sessões, cache de adapters |
| **Arquivos** | Cloud Storage | Catálogos YAML, artefatos, backups |

### Processamento Assíncrono

| Serviço | Uso |
|--------|-----|
| **Cloud Tasks** | Fila de processamento de skills |
| **Pub/Sub** | Event streaming, integração com sistemas externos |
| **Cloud Scheduler** | Agendamento de tasks periódicas |

### Observabilidade & Segurança

| Serviço | Função |
|--------|--------|
| **Cloud Logging** | Logs centralizados (estruturados) |
| **Cloud Monitoring** | Métricas e alertas |
| **Cloud Trace** | Distributed tracing |
| **Cloud Debugger** | Debug remoto em produção |
| **Secret Manager** | Gerenciamento de credenciais |
| **Cloud IAM** | Controle de acesso baseado em roles |
| **Cloud Armor** | DDoS protection e WAF |

### Autenticação & Autorização

| Camada | Serviço GCP |
|-------|-----------|
| **Identidade** | Cloud Identity / Workspace |
| **OAuth 2.0** | Google Cloud Identity Platform |
| **RBAC** | Cloud IAM |
| **JWT** | Gerados pelo backend, validados em Cloud Endpoints |

### Frontend - Firebase Hosting

| Componente | Tecnologia |
|-----------|-----------|
| **Framework** | React 18 + TypeScript |
| **State** | Zustand / Redux Toolkit |
| **UI** | Material-UI v5 + Tailwind CSS |
| **Hosting** | Firebase Hosting |
| **Real-time** | Firestore listeners + WebSockets |
| **Authentication** | Firebase Authentication |

### Integrações Externas

| Sistema | Método | Autenticação |
|---------|--------|--------------|
| Jira | REST API v3 | OAuth 2.0 (armazenado em Secret Manager) |
| Confluence | REST API | OAuth 2.0 (armazenado em Secret Manager) |
| GitHub | REST API + Git | Personal Access Token (Secret Manager) |

### DevOps & CI/CD

| Ferramenta | Uso |
|-----------|-----|
| **Cloud Build** | Build e teste automático |
| **Artifact Registry** | Registro de container images |
| **Cloud Deploy** | Deployment orquestrado |
| **Terraform** | Infrastructure as Code |
| **GitHub Actions** | CI/CD pipeline |

---

## 8. Estrutura de Diretórios

```
bk-assistente/
├── src/
│   ├── core/
│   │   ├── orchestrator.ts          # Orquestrador central
│   │   ├── skill.base.ts            # Classe base para skills
│   │   └── execution-context.ts     # Contexto de execução
│   │
│   ├── skills/
│   │   ├── engineering-bv/
│   │   │   ├── index.ts
│   │   │   ├── analyzer.ts
│   │   │   ├── proposal-generator.ts
│   │   │   └── types.ts
│   │   │
│   │   └── pre-development/         # Futura skill
│   │
│   ├── adapters/
│   │   ├── jira/
│   │   │   ├── client.ts
│   │   │   ├── mapper.ts
│   │   │   └── types.ts
│   │   ├── confluence/
│   │   │   ├── client.ts
│   │   │   ├── search.ts
│   │   │   └── types.ts
│   │   └── github/
│   │       ├── client.ts
│   │       ├── catalog-parser.ts
│   │       └── types.ts
│   │
│   ├── approval/
│   │   ├── manager.ts
│   │   ├── firestore-repository.ts  # Firestore implementation
│   │   └── types.ts
│   │
│   ├── infrastructure/
│   │   ├── firestore.ts             # Firestore client
│   │   ├── memorystore.ts           # Redis client
│   │   ├── cloud-logging.ts         # Google Cloud Logging
│   │   ├── secrets.ts               # Secret Manager integration
│   │   └── gcp-config.ts
│   │
│   ├── api/
│   │   ├── routes.ts
│   │   ├── controllers.ts
│   │   └── middleware.ts
│   │
│   ├── common/
│   │   ├── logger.ts
│   │   ├── config.ts
│   │   └── utils.ts
│   │
│   └── main.ts                      # Entry point (Express)
│
├── functions/                        # Cloud Functions
│   ├── webhooks/
│   │   ├── jira-webhook.ts
│   │   └── github-webhook.ts
│   │
│   └── tasks/
│       └── process-skill.ts
│
├── infrastructure/
│   ├── terraform/
│   │   ├── main.tf
│   │   ├── variables.tf
│   │   ├── outputs.tf
│   │   ├── cloud-run.tf
│   │   ├── firestore.tf
│   │   └── secrets.tf
│   │
│   └── docker/
│       ├── Dockerfile
│       └── .dockerignore
│
├── tests/
│   ├── unit/
│   ├── integration/
│   └── e2e/
│
├── docs/
│   ├── api.openapi.yaml
│   ├── architecture.md
│   ├── gcp-setup.md
│   └── deployment.md
│
├── .github/workflows/
│   ├── build.yml
│   ├── deploy.yml
│   └── test.yml
│
├── package.json
├── tsconfig.json
├── Dockerfile
└── cloudbuild.yaml
```

---

## 9. Requisitos Não-Funcionais

### 9.1 Performance

- **Latência:** P99 < 5 segundos (sem aguardar aprovação)
- **Throughput:** Mínimo 10 requisições simultâneas
- **Cache:** Dados Confluence cached com TTL 1h

### 9.2 Disponibilidade

- **SLA Target:** 99.5% uptime
- **RTO:** Máximo 1 hora
- **RPO:** Zero (dados críticos replicados)

### 9.3 Escalabilidade

- Arquitetura stateless (fácil horizontal scaling)
- Load balancer distribuindo requisições
- Database conexão pooling

---

## 9. Deployment & Operações no GCP

### 9.1 Fluxo de Deployment

```
┌──────────────────────────────────────────────────────────────┐
│                   Desenvolvedor (git push)                   │
└────────────────────────┬─────────────────────────────────────┘
                         │
                         ▼
        ┌────────────────────────────────┐
        │     GitHub Actions / Cloud     │
        │          Build Trigger         │
        └────────┬──────────────────────┘
                 │
    ┌────────────┼───────────────┐
    │            │               │
    ▼            ▼               ▼
┌────────┐ ┌─────────┐  ┌──────────────┐
│  Test  │ │  Build  │  │   Push to    │
│  Unit  │ │Container│  │  Artifact    │
└────────┘ └─────────┘  │  Registry    │
                        └──────────────┘
                               │
                               ▼
                  ┌────────────────────────┐
                  │   Cloud Deploy ou      │
                  │   Manual Approval      │
                  └────────┬───────────────┘
                           │
        ┌──────────────────┼──────────────────┐
        │                  │                  │
        ▼                  ▼                  ▼
    ┌────────┐      ┌────────────┐     ┌─────────┐
    │  DEV   │      │   STAGING  │     │  PROD   │
    │Cloud Run│      │ Cloud Run  │     │Cloud Run │
    └────────┘      └────────────┘     └─────────┘
```

### 9.2 Configuração GCP (Terraform)

**Principais Recursos:**

```hcl
# Cloud Run - API Backend
resource "google_cloud_run_service" "api" {
  name     = "bv-assistente-api"
  location = "us-central1"
  
  template {
    spec {
      containers {
        image = "gcr.io/project/assistente-api:${var.image_tag}"
        env {
          name  = "ENVIRONMENT"
          value = var.environment
        }
        env {
          name = "DATABASE_CONNECTION"
          value_from {
            secret_key_ref {
              name = google_secret_manager_secret.db_connection.id
              key  = "latest"
            }
          }
        }
      }
      service_account_name = google_service_account.api.email
    }
  }
}

# Firestore Database
resource "google_firestore_database" "database" {
  project     = var.project_id
  name        = "(default)"
  location_id = "us-central1"
  type        = "FIRESTORE_NATIVE"
}

# Memorystore Redis
resource "google_redis_instance" "cache" {
  name           = "bv-assistente-cache"
  memory_size_gb = 2
  tier           = "standard"
  region         = "us-central1"
}

# Cloud SQL PostgreSQL (opcional)
resource "google_sql_database_instance" "database" {
  name             = "bv-assistente-db"
  database_version = "POSTGRES_15"
  
  settings {
    tier = "db-custom-2-8192"
  }
}

# Secret Manager
resource "google_secret_manager_secret" "jira_oauth" {
  secret_id = "jira-oauth-token"
}

# Cloud Logging (automatic)
# Cloud Monitoring (automatic)
# Cloud Trace (automatic)
```

### 9.3 Variáveis de Ambiente & Secrets

```env
# .env.example (NÃO commitar valores reais!)

# GCP
GCP_PROJECT_ID=seu-projeto-gcp
GCP_REGION=us-central1

# Ambiente
NODE_ENV=production
ENVIRONMENT=prod

# Database
DATABASE_HOST=<cloudsql-ip>
DATABASE_PORT=5432
DATABASE_NAME=assistente_db
# PASSWORD em Secret Manager: database-password

# Cache
REDIS_HOST=<memorystore-ip>
REDIS_PORT=6379
# PASSWORD em Secret Manager: redis-password

# Firestore
FIRESTORE_DATABASE=bv-assistente

# OAuth & Integrations
# Armazenados em Secret Manager:
# - jira-oauth-client-id
# - jira-oauth-client-secret
# - confluence-api-token
# - github-personal-token
# - slack-webhook-url (optional)
```

### 9.4 Monitoramento & Alertas

**Cloud Monitoring:**
- Latência de API (P50, P95, P99)
- Taxa de erro (5xx, timeouts)
- Utilização de CPU e memória
- Execuções de skills por hora
- Taxa de aprovação humana

**Alertas Automáticos:**
```
- Latência P99 > 5s
- Taxa de erro > 1%
- Firestore quota > 80%
- Redis evictions > 0
- Cloud Run não saudável
```

**Dashboards:**
- Overview geral (SLA, uptime, throughput)
- Performance por skill
- Taxa de aprovação e tempos
- Erros e debugging
- Custo de recursos GCP

---

## 10. Próximos Passos (Roadmap)

### Fase 1: MVP (Semanas 1-4)
- [ ] Implementar Orchestrator
- [ ] Skill Engenharia BV (básico)
- [ ] Adapter Jira
- [ ] Adapter Confluence
- [ ] Adapter GitHub
- [ ] Sistema de aprovação (básico)

### Fase 2: Refinamento (Semanas 5-8)
- [ ] Dashboard de aprovação
- [ ] Melhorias no AI grounding
- [ ] Caching otimizado
- [ ] Testes E2E

### Fase 3: Futuro
- [ ] Skill Pré-Desenvolvimento
- [ ] Mais skills especializadas
- [ ] Analytics e feedback loop
- [ ] Integração com ferramenta de CI/CD

---

## 11. Referências e Padrões

### Documentos Corporativos
- [Padrões de Engenharia BV](confluence://bv-engineering-patterns)
- [Catálogo de Skills](github://bv/skills-catalog)

### Padrões Técnicos
- [12 Factor App](https://12factor.net/)
- [API Design Best Practices](https://restfulapi.net/)
- [Clean Code Architecture](https://blog.cleancoder.com/uncle-bob/2012/08/13/the-clean-architecture.html)

---

**Versão:** 1.0  
**Última atualização:** 2026-06-26  
**Responsáveis:** Arquitetura, Time de IA
