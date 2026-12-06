# ADR-006: files (PDFs, images, artifacts, chunks, exports) live in Cloud Storage;
# state lives in Firestore (see ../firestore). NFR-21: no direct client access,
# except the demo bucket's public read (UI-03's pre-generated static JSON, served to
# the `viewer` role without ever calling the API).

resource "google_storage_bucket" "runs" {
  project                     = var.project_id
  name                        = var.runs_bucket_name
  location                    = var.region
  storage_class               = "STANDARD"
  uniform_bucket_level_access = true
  force_destroy               = false

  versioning {
    enabled = false
  }
}

resource "google_storage_bucket" "demo_exports" {
  project                     = var.project_id
  name                        = var.demo_bucket_name
  location                    = var.region
  storage_class               = "STANDARD"
  uniform_bucket_level_access = true
  force_destroy               = false
}

# NFR-21: the demo bucket is the one deliberate exception to "no direct client
# access" — its exports are public documents by design (UI-03).
resource "google_storage_bucket_iam_member" "demo_exports_public_read" {
  bucket = google_storage_bucket.demo_exports.name
  role   = "roles/storage.objectViewer"
  member = "allUsers"
}

resource "google_storage_bucket_iam_member" "runs_api_writer" {
  bucket = google_storage_bucket.runs.name
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${var.api_service_account_email}"
}

resource "google_storage_bucket_iam_member" "runs_worker_writer" {
  bucket = google_storage_bucket.runs.name
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${var.worker_service_account_email}"
}

resource "google_storage_bucket_iam_member" "demo_exports_worker_writer" {
  bucket = google_storage_bucket.demo_exports.name
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${var.worker_service_account_email}"
}
