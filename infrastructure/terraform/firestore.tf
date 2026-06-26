# Google Cloud Firestore Configuration

resource "google_firestore_database" "database" {
  project                 = var.project_id
  name                    = "(default)"
  location_id             = var.firestore_location
  type                    = "FIRESTORE_NATIVE"
  concurrency_mode        = "OPTIMISTIC"
  app_engine_integration_mode = "DISABLED"

  # Configuração de retenção de dados
  delete_protection_state = "DELETE_PROTECTION_ENABLED"

  labels = var.labels
}

# Collection: executions
resource "google_firestore_index" "executions_status" {
  project             = var.project_id
  database            = google_firestore_database.database.name
  collection          = "executions"
  query_scope         = "COLLECTION"
  delete_protection   = "DELETE_PROTECTION_ENABLED"

  fields {
    field_path = "status"
    order      = "ASCENDING"
  }

  fields {
    field_path = "createdAt"
    order      = "DESCENDING"
  }
}

resource "google_firestore_index" "executions_user" {
  project             = var.project_id
  database            = google_firestore_database.database.name
  collection          = "executions"
  query_scope         = "COLLECTION"
  delete_protection   = "DELETE_PROTECTION_ENABLED"

  fields {
    field_path = "userId"
    order      = "ASCENDING"
  }

  fields {
    field_path = "createdAt"
    order      = "DESCENDING"
  }
}

resource "google_firestore_index" "executions_skill" {
  project             = var.project_id
  database            = google_firestore_database.database.name
  collection          = "executions"
  query_scope         = "COLLECTION"
  delete_protection   = "DELETE_PROTECTION_ENABLED"

  fields {
    field_path = "skillId"
    order      = "ASCENDING"
  }

  fields {
    field_path = "createdAt"
    order      = "DESCENDING"
  }
}

# Collection: approvals
resource "google_firestore_index" "approvals_status" {
  project             = var.project_id
  database            = google_firestore_database.database.name
  collection          = "approvals"
  query_scope         = "COLLECTION"
  delete_protection   = "DELETE_PROTECTION_ENABLED"

  fields {
    field_path = "status"
    order      = "ASCENDING"
  }

  fields {
    field_path = "createdAt"
    order      = "DESCENDING"
  }
}

resource "google_firestore_index" "approvals_assignee" {
  project             = var.project_id
  database            = google_firestore_database.database.name
  collection          = "approvals"
  query_scope         = "COLLECTION"
  delete_protection   = "DELETE_PROTECTION_ENABLED"

  fields {
    field_path = "assigneeGroupId"
    order      = "ASCENDING"
  }

  fields {
    field_path = "createdAt"
    order      = "DESCENDING"
  }
}

# Collection: audit-logs
resource "google_firestore_index" "audit_logs_action" {
  project             = var.project_id
  database            = google_firestore_database.database.name
  collection          = "audit-logs"
  query_scope         = "COLLECTION"
  delete_protection   = "DELETE_PROTECTION_ENABLED"

  fields {
    field_path = "action"
    order      = "ASCENDING"
  }

  fields {
    field_path = "timestamp"
    order      = "DESCENDING"
  }
}

resource "google_firestore_index" "audit_logs_actor" {
  project             = var.project_id
  database            = google_firestore_database.database.name
  collection          = "audit-logs"
  query_scope         = "COLLECTION"
  delete_protection   = "DELETE_PROTECTION_ENABLED"

  fields {
    field_path = "actor"
    order      = "ASCENDING"
  }

  fields {
    field_path = "timestamp"
    order      = "DESCENDING"
  }
}

# Firestore Backup (automático via Google Cloud)
resource "google_datastore_backup_schedule" "backup" {
  project           = var.project_id
  database          = google_firestore_database.database.id
  retention_ttl     = "${var.backup_retention_days * 24}h"
  recurrence        = "DAILY"
  location          = var.firestore_location
}

# Output
output "firestore_database_id" {
  value       = google_firestore_database.database.id
  description = "ID do Firestore Database"
}

output "firestore_location" {
  value       = google_firestore_database.database.location_id
  description = "Localização do Firestore"
}
