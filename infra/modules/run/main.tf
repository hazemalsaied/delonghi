# ADR-007: the API is a Cloud Run service that scales to zero (INF-05). ARCH-41:
# the worker runs as TWO distinct Cloud Run Jobs — `worker-analysis` (sequence A)
# and `worker-generation` (sequence B) — sharing the same image with a different
# entry point per job.
#
# The entry point is selected by `args`: `Dockerfile.worker` sets
# `ENTRYPOINT ["python", "-m"]`, so each job passes the module it must run
# (`delonghi.worker.analysis` / `.generation`). The Cloud Scheduler resume
# (ARCH-44, SCH-05) overrides these args with `delonghi.worker.resume` on the
# generation job, see ../scheduler.
#
# Environment variable names are the contract of
# `delonghi.adapters.registry.gcp_runtime`: `GOOGLE_CLOUD_PROJECT` and
# `DELONGHI_RUNS_BUCKET` are required, and the `DELONGHI_CONFIG`/`DELONGHI_PRICING`
# paths point at the `config/` directory both images ship. Without the pricing
# path, the worker would silently run every off-peak job at peak price (SCH-03).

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
        name  = "GOOGLE_CLOUD_PROJECT"
        value = var.project_id
      }
      env {
        name  = "DELONGHI_RUNS_BUCKET"
        value = var.runs_bucket_name
      }
      env {
        name  = "DELONGHI_CONFIG"
        value = "/app/config/default.yaml"
      }
      env {
        name  = "DELONGHI_PRICING"
        value = "/app/config/pricing.yaml"
      }
      env {
        name  = "DELONGHI_PRESETS_DIR"
        value = "/app/config/presets"
      }
      env {
        name  = "ENVIRONMENT"
        value = var.environment
      }

      # API-06 : ce que la route de déclenchement vérifie et ce qu'elle démarre.
      env {
        name  = "DELONGHI_TRIGGER_AUDIENCE"
        value = var.trigger_audience
      }
      env {
        name  = "DELONGHI_TRIGGER_SERVICE_ACCOUNT"
        value = var.pubsub_pusher_service_account_email
      }
      env {
        name  = "DELONGHI_WORKER_JOB_ANALYSIS"
        value = "delonghi-worker-analysis"
      }
      env {
        name  = "DELONGHI_WORKER_JOB_GENERATION"
        value = "delonghi-worker-generation"
      }
      env {
        name  = "DELONGHI_REGION"
        value = var.region
      }

      # CFG-06: only the reference is here; the value never leaves Secret Manager.
      dynamic "env" {
        for_each = var.model_secret_ids
        content {
          name = env.key
          value_source {
            secret_key_ref {
              secret  = env.value
              version = "latest"
            }
          }
        }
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

        # ARCH-41: this is what makes the two jobs distinct.
        args = ["delonghi.worker.${each.value}"]

        env {
          name  = "GOOGLE_CLOUD_PROJECT"
          value = var.project_id
        }
        env {
          name  = "DELONGHI_RUNS_BUCKET"
          value = var.runs_bucket_name
        }
        env {
          name  = "DELONGHI_CONFIG"
          value = "/app/config/default.yaml"
        }
        env {
          name  = "DELONGHI_PRICING"
          value = "/app/config/pricing.yaml"
        }
        env {
          name  = "ENVIRONMENT"
          value = var.environment
        }

        # CFG-06: the worker is the side that calls the models, so it needs the keys.
        dynamic "env" {
          for_each = var.model_secret_ids
          content {
            name = env.key
            value_source {
              secret_key_ref {
                secret  = env.value
                version = "latest"
              }
            }
          }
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
