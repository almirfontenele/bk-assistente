terraform {
  required_version = ">= 1.0"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
    google-beta = {
      source  = "hashicorp/google-beta"
      version = "~> 6.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.0"
    }
  }

  # Configurar backend remoto (GCS)
  # Descomente após criar o bucket
  # backend "gcs" {
  #   bucket = "seu-projeto-gcp-terraform-state"
  #   prefix = "assistente"
  # }
}

provider "google" {
  project = var.project_id
  region  = var.region

  default_labels {
    labels = var.labels
  }
}

provider "google-beta" {
  project = var.project_id
  region  = var.region

  default_labels {
    labels = var.labels
  }
}

# Habilitar APIs necessárias
resource "google_project_service" "apis" {
  for_each = toset([
    "run.googleapis.com",
    "firestore.googleapis.com",
    "redis.googleapis.com",
    "sqladmin.googleapis.com",
    "compute.googleapis.com",
    "servicenetworking.googleapis.com",
    "cloudlogging.googleapis.com",
    "monitoring.googleapis.com",
    "cloudtrace.googleapis.com",
    "cloudbuild.googleapis.com",
    "artifactregistry.googleapis.com",
    "cloudtasks.googleapis.com",
    "pubsub.googleapis.com",
    "cloudfunctions.googleapis.com",
    "cloudscheduler.googleapis.com",
    "secretmanager.googleapis.com",
    "iam.googleapis.com",
  ])

  service            = each.value
  disable_on_destroy = false
}

# Notificação por email (optional)
resource "google_monitoring_notification_channel" "email" {
  count = var.notification_email != "" ? 1 : 0

  display_name = "Email Notification"
  type         = "email"

  labels = {
    email_address = var.notification_email
  }

  enabled = true
}

# Artefact Registry para Docker images
resource "google_artifact_registry_repository" "docker" {
  location      = var.region
  repository_id = "assistente-registry"
  format        = "DOCKER"
  description   = "Docker repository for BV Assistente"

  cleanup_policies {
    id     = "delete-old-images"
    action = "DELETE"
    condition {
      tag_state             = "UNTAGGED"
      newer_than_days       = 30
    }
  }
}

# Service Account para Secret Manager
resource "google_service_account" "secrets_manager" {
  account_id   = "secrets-manager"
  display_name = "Service Account para gerenciar Secrets"
}

# Criar secrets no Secret Manager
resource "google_secret_manager_secret" "jira_client_id" {
  secret_id = "jira-oauth-client-id"
  replication {
    auto {}
  }
}

resource "google_secret_manager_secret_version" "jira_client_id" {
  secret      = google_secret_manager_secret.jira_client_id.id
  secret_data = var.secrets.jira_oauth_client_id
}

resource "google_secret_manager_secret" "jira_client_secret" {
  secret_id = "jira-oauth-client-secret"
  replication {
    auto {}
  }
}

resource "google_secret_manager_secret_version" "jira_client_secret" {
  secret      = google_secret_manager_secret.jira_client_secret.id
  secret_data = var.secrets.jira_oauth_client_secret
}

resource "google_secret_manager_secret" "confluence_token" {
  secret_id = "confluence-api-token"
  replication {
    auto {}
  }
}

resource "google_secret_manager_secret_version" "confluence_token" {
  secret      = google_secret_manager_secret.confluence_token.id
  secret_data = var.secrets.confluence_api_token
}

resource "google_secret_manager_secret" "github_token" {
  secret_id = "github-personal-token"
  replication {
    auto {}
  }
}

resource "google_secret_manager_secret_version" "github_token" {
  secret      = google_secret_manager_secret.github_token.id
  secret_data = var.secrets.github_token
}

# Outputs principais
output "project_id" {
  value       = var.project_id
  description = "ID do projeto GCP"
}

output "region" {
  value       = var.region
  description = "Região padrão"
}

output "environment" {
  value       = var.environment
  description = "Ambiente de deployment"
}

output "artifact_registry_url" {
  value       = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.docker.repository_id}"
  description = "URL do Artifact Registry para Docker"
}
