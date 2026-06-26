# Cloud Run Service para API Backend

resource "google_service_account" "api" {
  account_id   = "assistente-api"
  display_name = "BV Assistente API Service Account"
}

# Atribuir roles essenciais
resource "google_project_iam_member" "api_firestore" {
  project = var.project_id
  role    = "roles/firestore.user"
  member  = "serviceAccount:${google_service_account.api.email}"
}

resource "google_project_iam_member" "api_redis" {
  project = var.project_id
  role    = "roles/redis.editor"
  member  = "serviceAccount:${google_service_account.api.email}"
}

resource "google_project_iam_member" "api_secrets" {
  project = var.project_id
  role    = "roles/secretmanager.secretAccessor"
  member  = "serviceAccount:${google_service_account.api.email}"
}

resource "google_project_iam_member" "api_logging" {
  project = var.project_id
  role    = "roles/logging.logWriter"
  member  = "serviceAccount:${google_service_account.api.email}"
}

resource "google_project_iam_member" "api_monitoring" {
  project = var.project_id
  role    = "roles/monitoring.metricWriter"
  member  = "serviceAccount:${google_service_account.api.email}"
}

resource "google_project_iam_member" "api_cloud_sql" {
  project = var.project_id
  role    = "roles/cloudsql.client"
  member  = "serviceAccount:${google_service_account.api.email}"
}

resource "google_project_iam_member" "api_cloud_tasks" {
  project = var.project_id
  role    = "roles/cloudtasks.enqueuer"
  member  = "serviceAccount:${google_service_account.api.email}"
}

resource "google_project_iam_member" "api_pubsub" {
  project = var.project_id
  role    = "roles/pubsub.publisher"
  member  = "serviceAccount:${google_service_account.api.email}"
}

# Cloud Run Service
resource "google_cloud_run_service" "api" {
  name     = "bv-assistente-api"
  location = var.region

  template {
    spec {
      service_account_name = google_service_account.api.email

      containers {
        image = var.api_image

        # Resource limits
        resources {
          limits = {
            cpu    = "2"
            memory = "1Gi"
          }
        }

        # Variáveis de ambiente
        env {
          name  = "ENVIRONMENT"
          value = var.environment
        }

        env {
          name  = "GCP_PROJECT_ID"
          value = var.project_id
        }

        env {
          name  = "GCP_REGION"
          value = var.region
        }

        env {
          name  = "FIRESTORE_DATABASE"
          value = google_firestore_database.database.name
        }

        env {
          name  = "REDIS_HOST"
          value = google_redis_instance.cache.host
        }

        env {
          name  = "REDIS_PORT"
          value = tostring(google_redis_instance.cache.port)
        }

        # Secrets do Secret Manager
        env {
          name = "JIRA_OAUTH_CLIENT_ID"
          value_from {
            secret_key_ref {
              name = google_secret_manager_secret.jira_client_id.id
              key  = "latest"
            }
          }
        }

        env {
          name = "JIRA_OAUTH_CLIENT_SECRET"
          value_from {
            secret_key_ref {
              name = google_secret_manager_secret.jira_client_secret.id
              key  = "latest"
            }
          }
        }

        env {
          name = "CONFLUENCE_API_TOKEN"
          value_from {
            secret_key_ref {
              name = google_secret_manager_secret.confluence_token.id
              key  = "latest"
            }
          }
        }

        env {
          name = "GITHUB_TOKEN"
          value_from {
            secret_key_ref {
              name = google_secret_manager_secret.github_token.id
              key  = "latest"
            }
          }
        }

        ports {
          container_port = 3000
        }

        # Health checks
        liveness_probe {
          http_get {
            path = "/health"
            port = 3000
          }
          initial_delay_seconds = 10
          period_seconds        = 10
        }

        startup_probe {
          http_get {
            path = "/health"
            port = 3000
          }
          initial_delay_seconds = 30
          failure_threshold     = 3
          period_seconds        = 5
        }
      }

      # Configurações de timeout
      timeout_seconds = 300

      # Configurações de escaling
      max_instances = 100
    }

    metadata {
      annotations = {
        "autoscaling.knative.dev/minScale"      = "2"
        "autoscaling.knative.dev/maxScale"      = "100"
        "run.googleapis.com/client-name"         = "terraform"
        "run.googleapis.com/cloudsql-instances" = google_sql_database_instance.database.connection_name
      }
    }
  }

  # Permitir acesso público (será restrito por IAM)
  traffic {
    percent         = 100
    latest_revision = true
  }

  depends_on = [
    google_firestore_database.database,
    google_redis_instance.cache,
    google_sql_database_instance.database,
  ]
}

# IAM para acesso público com autenticação
resource "google_cloud_run_service_iam_member" "public" {
  service       = google_cloud_run_service.api.name
  location      = google_cloud_run_service.api.location
  role          = "roles/run.invoker"
  member        = "allUsers"
  depends_on    = [google_cloud_run_service.api]
}

# Cloud Load Balancer (opcional, para múltiplas regiões)
resource "google_compute_backend_service" "api" {
  name            = "bv-assistente-backend"
  protocol        = "HTTPS"
  port_name       = "http"
  timeout_sec     = 300
  health_checks   = [google_compute_health_check.api.id]
  session_affinity = "NONE"

  backend {
    group          = google_compute_network_endpoint_group.cloudrun.id
    balancing_mode = "RATE"
    max_rate       = 100
  }

  depends_on = [google_cloud_run_service.api]
}

resource "google_compute_health_check" "api" {
  name = "bv-assistente-health-check"

  https_health_check {
    port         = "443"
    request_path = "/health"
  }

  check_interval_sec  = 15
  timeout_sec         = 5
  unhealthy_threshold = 3
  healthy_threshold   = 2
}

resource "google_compute_network_endpoint_group" "cloudrun" {
  name                  = "bv-assistente-neg"
  network_endpoint_type = "SERVERLESS"
  region                = var.region

  cloud_run {
    service = google_cloud_run_service.api.name
  }
}

# Outputs
output "cloud_run_url" {
  value       = google_cloud_run_service.api.status[0].url
  description = "URL do Cloud Run Service"
}

output "cloud_run_service_name" {
  value       = google_cloud_run_service.api.name
  description = "Nome do serviço Cloud Run"
}

output "service_account_email" {
  value       = google_service_account.api.email
  description = "Email da Service Account"
}
