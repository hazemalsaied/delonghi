# CFG-06: secret containers only. Values are set manually (console or `gcloud
# secrets versions add`), never committed to this repository nor passed as a
# Terraform variable — Terraform state would otherwise hold the secret in plaintext.
locals {
  secret_ids = [
    "deepseek-api-key",
    "langfuse-public-key",
    "langfuse-secret-key",
  ]
}

resource "google_secret_manager_secret" "secrets" {
  for_each  = toset(local.secret_ids)
  project   = var.project_id
  secret_id = each.value

  replication {
    auto {}
  }
}

resource "google_secret_manager_secret_iam_member" "api_access" {
  for_each  = toset(local.secret_ids)
  project   = var.project_id
  secret_id = google_secret_manager_secret.secrets[each.value].secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${var.api_service_account_email}"
}

resource "google_secret_manager_secret_iam_member" "worker_access" {
  for_each  = toset(local.secret_ids)
  project   = var.project_id
  secret_id = google_secret_manager_secret.secrets[each.value].secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${var.worker_service_account_email}"
}
