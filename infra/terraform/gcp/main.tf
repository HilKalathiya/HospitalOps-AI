locals {
  services = [
    "run.googleapis.com",
    "artifactregistry.googleapis.com",
    "secretmanager.googleapis.com",
    "cloudbuild.googleapis.com",
  ]
  registry       = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.images.repository_id}"
  backend_image  = "${local.registry}/backend:${var.image_tag}"
  frontend_image = "${local.registry}/frontend:${var.image_tag}"

  # Without Redis, sessions and rate limits live in process memory: run exactly one instance.
  backend_max = var.redis_url == "" ? 1 : var.backend_max_instances

  secrets = merge(
    {
      MONGODB_URI    = var.mongodb_uri
      JWT_SECRET_KEY = random_password.jwt.result
    },
    var.redis_url == "" ? {} : { REDIS_URL = var.redis_url },
    var.groq_api_key == "" ? {} : { GROQ_API_KEY = var.groq_api_key },
    var.alert_webhook_url == "" ? {} : { ALERT_WEBHOOK_URL = var.alert_webhook_url },
  )

  plain_env = {
    APP_ENV                   = "production"
    MONGODB_DATABASE          = var.mongodb_database
    LLM_PROVIDER              = var.llm_provider
    AUTH_COOKIE_SECURE        = "true"
    SEED_DEMO_USERS           = tostring(var.seed_demo_users)
    SEED_KNOWLEDGE_ON_STARTUP = "true"
    # Generates the synthetic demo hospital once, only if the database has no departments.
    SEED_OPERATIONAL_DATA_ON_STARTUP = tostring(var.seed_demo_users)
    # Cloud Run throttles CPU between requests, so a background loop is unreliable: run on demand.
    MONITORING_INTERVAL_MINUTES = "0"
    LOG_LEVEL                   = "INFO"
  }
}

resource "google_project_service" "apis" {
  for_each           = toset(local.services)
  service            = each.value
  disable_on_destroy = false
}

# ── Container registry ───────────────────────────────────────────────────────

resource "google_artifact_registry_repository" "images" {
  repository_id = "hospitalops"
  location      = var.region
  format        = "DOCKER"
  description   = "HospitalOps AI container images"

  cleanup_policies {
    id     = "keep-recent"
    action = "KEEP"
    most_recent_versions {
      keep_count = 5
    }
  }

  depends_on = [google_project_service.apis]
}

# ── Secrets ──────────────────────────────────────────────────────────────────

resource "random_password" "jwt" {
  length  = 48
  special = false
}

resource "google_secret_manager_secret" "app" {
  for_each  = nonsensitive(toset(keys(local.secrets)))
  secret_id = "hospitalops-${lower(replace(each.value, "_", "-"))}"

  replication {
    auto {}
  }

  depends_on = [google_project_service.apis]
}

resource "google_secret_manager_secret_version" "app" {
  for_each    = google_secret_manager_secret.app
  secret      = each.value.id
  secret_data = local.secrets[each.key]
}

# ── Backend (FastAPI) ────────────────────────────────────────────────────────

resource "google_service_account" "backend" {
  account_id   = "hospitalops-backend"
  display_name = "HospitalOps backend (Cloud Run)"
}

resource "google_secret_manager_secret_iam_member" "backend_access" {
  for_each  = google_secret_manager_secret.app
  secret_id = each.value.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.backend.email}"
}

resource "google_cloud_run_v2_service" "backend" {
  name                = "hospitalops-backend"
  location            = var.region
  ingress             = "INGRESS_TRAFFIC_ALL"
  deletion_protection = false

  template {
    service_account = google_service_account.backend.email
    timeout         = "300s"

    scaling {
      min_instance_count = 0
      max_instance_count = local.backend_max
    }

    containers {
      image = local.backend_image

      ports {
        container_port = 8080
      }

      resources {
        limits = {
          cpu    = "1"
          memory = "2Gi"
        }
        cpu_idle          = true
        startup_cpu_boost = true
      }

      dynamic "env" {
        for_each = local.plain_env
        content {
          name  = env.key
          value = env.value
        }
      }

      dynamic "env" {
        for_each = google_secret_manager_secret.app
        content {
          name = env.key
          value_source {
            secret_key_ref {
              secret  = env.value.secret_id
              version = "latest"
            }
          }
        }
      }

      startup_probe {
        http_get {
          path = "/api/v1/health"
        }
        period_seconds    = 10
        timeout_seconds   = 5
        failure_threshold = 30
      }
    }
  }

  depends_on = [
    google_secret_manager_secret_version.app,
    google_secret_manager_secret_iam_member.backend_access,
  ]
}

# ── Frontend (nginx: SPA + /api proxy to the backend) ────────────────────────

resource "google_cloud_run_v2_service" "frontend" {
  name                = "hospitalops-frontend"
  location            = var.region
  ingress             = "INGRESS_TRAFFIC_ALL"
  deletion_protection = false

  template {
    scaling {
      min_instance_count = 0
      max_instance_count = 2
    }

    containers {
      image = local.frontend_image

      ports {
        container_port = 8080
      }

      resources {
        limits = {
          cpu    = "1"
          memory = "256Mi"
        }
        cpu_idle = true
      }

      env {
        name  = "BACKEND_URL"
        value = google_cloud_run_v2_service.backend.uri
      }

      env {
        name  = "BACKEND_HOST"
        value = trimprefix(google_cloud_run_v2_service.backend.uri, "https://")
      }
    }
  }
}

# Public demo: anyone with the link can open the app; the API still requires login.
resource "google_cloud_run_v2_service_iam_member" "public" {
  for_each = {
    backend  = google_cloud_run_v2_service.backend.name
    frontend = google_cloud_run_v2_service.frontend.name
  }
  name     = each.value
  location = var.region
  role     = "roles/run.invoker"
  member   = "allUsers"
}
