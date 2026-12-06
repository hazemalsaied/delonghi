# SCH-05: a Cloud Scheduler job triggers the resumption of `scheduled` steps at the
# start of each DeepSeek off-peak window (SPEC.md §9, ADR-013). The cron expression
# below matches the peak-window edges documented in config/pricing.yaml (converted
# to UTC: weekday peaks end at 04:00 and 10:00 UTC); it must be kept in sync by hand
# if those windows ever change — a future ticket could generate it from that file.
#
# IMPORTANT: double-check the Cloud Run Admin API path below against GCP's current
# documentation before `terraform apply` (not verified against a live API in this
# environment — see infra/README.md).
resource "google_cloud_scheduler_job" "resume_scheduled_steps" {
  project   = var.project_id
  region    = var.region
  name      = "delonghi-resume-scheduled-steps"
  schedule  = "0 4,10 * * 1-5"
  time_zone = "UTC"

  http_target {
    uri         = "https://${var.region}-run.googleapis.com/apis/run.googleapis.com/v1/namespaces/${var.project_id}/jobs/${var.worker_generation_job_name}:run"
    http_method = "POST"

    oauth_token {
      service_account_email = var.scheduler_service_account_email
    }
  }

  retry_config {
    retry_count = 3
  }
}
