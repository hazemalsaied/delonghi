variable "project_id" {
  description = "GCP project id (INF-01)."
  type        = string
}

variable "region" {
  description = "GCP region for every resource except Vertex AI, which only serves DeepSeek-V4.1-Flash from 'global' (INF-03)."
  type        = string
  default     = "europe-west1"

  validation {
    condition     = contains(["europe-west1", "europe-west9"], var.region)
    error_message = "region must be europe-west1 or europe-west9 (INF-03)."
  }
}

variable "environment" {
  description = "Deployment environment name (e.g. staging, production)."
  type        = string
  default     = "production"
}

variable "runs_bucket_name" {
  description = "Cloud Storage bucket holding runs/ artifacts (ADR-006, NAM-10)."
  type        = string
}

variable "demo_bucket_name" {
  description = "Cloud Storage bucket holding the pre-generated demo exports (UI-03)."
  type        = string
}

variable "billing_account_id" {
  description = "Billing account id the monthly budget (NFR-01, NFR-02) is attached to."
  type        = string
}

variable "budget_amount_eur" {
  description = "Monthly budget amount in EUR (NFR-01)."
  type        = number
  default     = 20
}

variable "worker_memory" {
  description = "Memory allocated to the worker Cloud Run Job (INF-06: at least 4 Gi)."
  type        = string
  default     = "4Gi"

  validation {
    condition     = can(regex("^([4-9]|[1-9][0-9]+)Gi$", var.worker_memory))
    error_message = "worker_memory must be at least 4Gi (INF-06)."
  }
}

variable "api_image" {
  description = "Container image for the api Cloud Run service (INF-04: distinct from the worker image, no Docling/Tesseract)."
  type        = string
}

variable "worker_image" {
  description = "Container image for the worker Cloud Run Job (INF-04)."
  type        = string
}

variable "alert_notification_channels" {
  description = "Monitoring notification channel ids for budget alerts (NFR-02)."
  type        = list(string)
  default     = []
}

variable "trigger_audience" {
  description = "Audience OIDC constante partagée par la souscription Pub/Sub et la route de déclenchement (API-06, ADR-031)."
  type        = string
  default     = "delonghi-pubsub-trigger"
}
