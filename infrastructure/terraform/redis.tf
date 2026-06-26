# Google Cloud Memorystore (Redis) Configuration

resource "google_redis_instance" "cache" {
  name           = "bv-assistente-cache"
  memory_size_gb = var.redis_memory_gb
  tier           = "standard"
  redis_version  = var.redis_version
  region         = var.region
  location_id    = "${var.region}-a"

  # Autenticação
  auth_enabled = true
  auth_string  = random_password.redis_auth.result

  # Conectividade
  connect_mode = "PRIVATE_SERVICE_ACCESS"

  # Replicação para HA
  replica_configuration {
    replica_count = var.environment == "prod" ? 1 : 0
  }

  # Políticas de despejo
  eviction_policy = "allkeys-lru"

  # Manutenção
  maintenance_policy {
    weekly_maintenance_window {
      day        = "SUNDAY"
      start_time = 3 # 03:00 UTC
    }
  }

  # Persistência (opcional, para dados críticos)
  persistence_config {
    persistence_type = var.environment == "prod" ? "RDB" : "DISABLED"
    rdb_snapshot_period = var.environment == "prod" ? "ONE_HOUR" : null
  }

  # Labels
  labels = var.labels

  depends_on = [
    google_service_networking_connection.private_vpc_connection
  ]
}

# Gerar senha aleatória para Redis
resource "random_password" "redis_auth" {
  length  = 32
  special = true
}

# Armazenar senha no Secret Manager
resource "google_secret_manager_secret" "redis_password" {
  secret_id = "redis-password"

  labels = var.labels

  replication {
    auto {}
  }
}

resource "google_secret_manager_secret_version" "redis_password" {
  secret      = google_secret_manager_secret.redis_password.id
  secret_data = random_password.redis_auth.result
}

# Configuração de rede privada
resource "google_compute_network" "network" {
  name = "bv-assistente-network"

  auto_create_subnetworks = false
}

resource "google_compute_subnetwork" "subnetwork" {
  name          = "bv-assistente-subnet"
  ip_cidr_range = "10.0.0.0/24"
  region        = var.region
  network       = google_compute_network.network.id

  labels = var.labels
}

# Private Service Access para Redis
resource "google_compute_global_address" "private_ip_address" {
  name          = "private-ip-address"
  purpose       = "VPC_PEERING"
  address_type  = "INTERNAL"
  prefix_length = 16
  network       = google_compute_network.network.id
}

resource "google_service_networking_connection" "private_vpc_connection" {
  network                 = google_compute_network.network.id
  service                 = "servicenetworking.googleapis.com"
  reserved_peering_ranges = [google_compute_global_address.private_ip_address.name]
}

# Firewall rules para Redis
resource "google_compute_firewall" "redis" {
  name    = "allow-redis"
  network = google_compute_network.network.id

  allow {
    protocol = "tcp"
    ports    = ["6379"]
  }

  source_ranges = ["10.0.0.0/24"]
  target_tags   = ["redis-client"]
}

# Monitoramento do Redis
resource "google_monitoring_alert_policy" "redis_memory" {
  display_name = "Redis Memory Usage High"
  combiner     = "OR"

  conditions {
    display_name = "Redis memory usage > 80%"

    condition_threshold {
      filter          = "resource.type=\"redis_instance\" AND resource.labels.instance_id=\"${google_redis_instance.cache.name}\" AND metric.type=\"redis.googleapis.com/stats/memory/usage_ratio\""
      duration        = "60s"
      comparison      = "COMPARISON_GT"
      threshold_value = 0.8

      aggregations {
        alignment_period  = "60s"
        per_series_aligner = "ALIGN_MEAN"
      }
    }
  }

  notification_channels = var.notification_email != "" ? [google_monitoring_notification_channel.email[0].id] : []

  depends_on = [google_redis_instance.cache]
}

resource "google_monitoring_alert_policy" "redis_evictions" {
  display_name = "Redis Evictions Detected"
  combiner     = "OR"

  conditions {
    display_name = "Redis evictions > 0"

    condition_threshold {
      filter          = "resource.type=\"redis_instance\" AND resource.labels.instance_id=\"${google_redis_instance.cache.name}\" AND metric.type=\"redis.googleapis.com/stats/evicted_keys\""
      duration        = "60s"
      comparison      = "COMPARISON_GT"
      threshold_value = 0

      aggregations {
        alignment_period   = "60s"
        per_series_aligner = "ALIGN_RATE"
      }
    }
  }

  notification_channels = var.notification_email != "" ? [google_monitoring_notification_channel.email[0].id] : []

  depends_on = [google_redis_instance.cache]
}

# Output
output "redis_host" {
  value       = google_redis_instance.cache.host
  description = "Host do Redis"
}

output "redis_port" {
  value       = google_redis_instance.cache.port
  description = "Port do Redis"
}

output "redis_auth_string" {
  value       = google_secret_manager_secret.redis_password.id
  description = "Reference ao Secret Manager para auth do Redis"
  sensitive   = true
}

output "redis_connection_string" {
  value       = "redis://default:${random_password.redis_auth.result}@${google_redis_instance.cache.host}:${google_redis_instance.cache.port}/0"
  description = "Connection string para Redis"
  sensitive   = true
}
