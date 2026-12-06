# ADR-007: the API is a Cloud Run service that scales to zero (INF-05). ARCH-41:
# the worker runs as TWO distinct Cloud Run Jobs — `worker-analysis` (sequence A)
# and `worker-generation` (sequence B) — sharing the same image with a different
# entry point per job (the actual entry-point command/args are T-044's own
# deliverable, which builds the image; `WORKER_ENTRYPOINT` below is a placeholder
# env var until then, not a real CLI contract yet).

resource "google_cloud_run_v2_service" "api" {
  project  = var.project_id
  location = var.region
  name     = "delonghi-api"

  template {
    service_account = var.api_service_account_email

    # INF-05: never kept warm.
    scaling {
      min_instance_count = 0
      max_instance_count = 10
    }

    containers {
      image = var.api_image

      env {
        name  = "RUNS_BUCKET"
        value = var.runs_bucket_name
      }
      env {
        name  = "ENVIRONMENT"
        value = var.environment
      }

      resources {
        limits = {
          cpu    = "1"
          memory = "512Mi"
        }
      }
    }
  }

  traffic {
    type    = "TRAFFIC_TARGET_ALLOCATION_TYPE_LATEST"
    percent = 100
  }
}

resource "google_cloud_run_v2_job" "worker" {
  for_each = toset(["analysis", "generation"])

  project  = var.project_id
  location = var.region
  name     = "delonghi-worker-${each.value}"

  template {
    template {
      service_account = var.worker_service_account_email

      containers {
        image = var.worker_image

        env {
          name  = "RUNS_BUCKET"
          value = var.runs_bucket_name
        }
        env {
          name  = "ENVIRONMENT"
          value = var.environment
        }
        env {
          name  = "WORKER_ENTRYPOINT"
          value = each.value
        }

        # INF-06: at least 4 Gi for Docling/Tesseract-heavy steps.
        resources {
          limits = {
            cpu    = "2"
            memory = var.worker_memory
          }
        }
      }

      max_retries = 1
      timeout     = "3600s"
    }
  }
}
