# Variáveis de Configuração

variable "project_id" {
  type        = string
  description = "ID do projeto GCP"
}

variable "region" {
  type        = string
  description = "Região GCP para deploy"
  default     = "us-central1"
}

variable "environment" {
  type        = string
  description = "Ambiente (dev, staging, prod)"
  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "Environment deve ser dev, staging ou prod."
  }
}

variable "api_image" {
  type        = string
  description = "URI da imagem Docker para Cloud Run"
}

variable "enable_cloud_sql" {
  type        = bool
  description = "Habilitar Cloud SQL (PostgreSQL)"
  default     = false
}

variable "cloud_sql_tier" {
  type        = string
  description = "Tier do Cloud SQL"
  default     = "db-custom-2-8192"
}

variable "redis_memory_gb" {
  type        = number
  description = "Tamanho da instância Redis em GB"
  default     = 2
  validation {
    condition     = contains([1, 2, 4, 8, 16, 32], var.redis_memory_gb)
    error_message = "Redis memory deve ser 1, 2, 4, 8, 16 ou 32 GB."
  }
}

variable "redis_version" {
  type        = string
  description = "Versão do Redis"
  default     = "7.0"
}

variable "firestore_location" {
  type        = string
  description = "Localização do Firestore"
  default     = "us-central1"
}

variable "cloud_run_min_instances" {
  type        = number
  description = "Número mínimo de instâncias do Cloud Run"
  default     = 2
  validation {
    condition     = var.cloud_run_min_instances > 0
    error_message = "Min instances deve ser maior que 0."
  }
}

variable "cloud_run_max_instances" {
  type        = number
  description = "Número máximo de instâncias do Cloud Run"
  default     = 100
}

variable "cloud_run_cpu" {
  type        = string
  description = "CPU do Cloud Run (2 ou 4)"
  default     = "2"
  validation {
    condition     = contains(["1", "2", "4"], var.cloud_run_cpu)
    error_message = "CPU deve ser 1, 2 ou 4."
  }
}

variable "cloud_run_memory" {
  type        = string
  description = "Memória do Cloud Run (512Mi, 1Gi, 2Gi, 4Gi, 8Gi)"
  default     = "1Gi"
}

variable "labels" {
  type        = map(string)
  description = "Labels para todos os recursos"
  default = {
    project     = "bv-assistente"
    team        = "engineering"
    managed_by  = "terraform"
  }
}

variable "notification_email" {
  type        = string
  description = "Email para notificações de alertas"
  default     = ""
}

variable "enable_backup" {
  type        = bool
  description = "Habilitar backups automáticos"
  default     = true
}

variable "backup_retention_days" {
  type        = number
  description = "Dias de retenção de backup"
  default     = 30
  validation {
    condition     = var.backup_retention_days >= 7 && var.backup_retention_days <= 365
    error_message = "Retention days deve ser entre 7 e 365."
  }
}

variable "enable_monitoring" {
  type        = bool
  description = "Habilitar Cloud Monitoring e alertas"
  default     = true
}

variable "log_retention_days" {
  type        = number
  description = "Dias de retenção de logs"
  default     = 30
}

# Secrets Management
variable "secrets" {
  type = object({
    jira_oauth_client_id     = string
    jira_oauth_client_secret = string
    confluence_api_token     = string
    github_token             = string
    database_password        = optional(string)
    redis_password           = optional(string)
  })
  description = "Secrets para integração com externos"
  sensitive   = true
}
