# INF-09: one service account per runtime component, each with only the roles it
# actually needs — never a project-wide editor/owner role.

resource "google_service_account" "api" {
  project      = var.project_id
  account_id   = "delonghi-api"
  display_name = "Delonghi API (Cloud Run service)"
}

resource "google_service_account" "worker" {
  project      = var.project_id
  account_id   = "delonghi-worker"
  display_name = "Delonghi worker (Cloud Run Job: analysis and generation steps)"
}

resource "google_service_account" "scheduler" {
  project      = var.project_id
  account_id   = "delonghi-scheduler"
  display_name = "Delonghi Cloud Scheduler (resumes scheduled steps, SCH-05)"
}

# The API reads/writes its own state and storage, publishes events, and triggers
# worker job executions — never a project-wide role.
resource "google_project_iam_member" "api_datastore_user" {
  project = var.project_id
  role    = "roles/datastore.user"
  member  = "serviceAccount:${google_service_account.api.email}"
}

resource "google_project_iam_member" "api_storage_object_admin" {
  project = var.project_id
  role    = "roles/storage.objectAdmin"
  member  = "serviceAccount:${google_service_account.api.email}"
}

resource "google_project_iam_member" "api_pubsub_publisher" {
  project = var.project_id
  role    = "roles/pubsub.publisher"
  member  = "serviceAccount:${google_service_account.api.email}"
}

resource "google_project_iam_member" "api_run_invoker" {
  project = var.project_id
  role    = "roles/run.invoker"
  member  = "serviceAccount:${google_service_account.api.email}"
}

resource "google_project_iam_member" "api_secret_accessor" {
  project = var.project_id
  role    = "roles/secretmanager.secretAccessor"
  member  = "serviceAccount:${google_service_account.api.email}"
}

# The worker calls model providers, reads/writes state and storage, and publishes
# the events it produces (book.ingested/book.updated, step.completed...).
resource "google_project_iam_member" "worker_datastore_user" {
  project = var.project_id
  role    = "roles/datastore.user"
  member  = "serviceAccount:${google_service_account.worker.email}"
}

resource "google_project_iam_member" "worker_storage_object_admin" {
  project = var.project_id
  role    = "roles/storage.objectAdmin"
  member  = "serviceAccount:${google_service_account.worker.email}"
}

resource "google_project_iam_member" "worker_pubsub_publisher" {
  project = var.project_id
  role    = "roles/pubsub.publisher"
  member  = "serviceAccount:${google_service_account.worker.email}"
}

resource "google_project_iam_member" "worker_secret_accessor" {
  project = var.project_id
  role    = "roles/secretmanager.secretAccessor"
  member  = "serviceAccount:${google_service_account.worker.email}"
}

# Cloud Scheduler only ever needs to invoke the worker job (SCH-05); nothing else.
resource "google_project_iam_member" "scheduler_run_invoker" {
  project = var.project_id
  role    = "roles/run.invoker"
  member  = "serviceAccount:${google_service_account.scheduler.email}"
}

# API-06 / ADR-031 : compte de service dont Pub/Sub signe le jeton OIDC pour appeler
# la route de déclenchement. Créé ici, et non dans `pubsub`, parce que `run` doit
# connaître son adresse pour la vérifier alors que `pubsub` a besoin de l'URL de
# `run` : les créer dans `pubsub` formerait un cycle entre les modules.
#
# Il ne reçoit aucun rôle au niveau du projet : son seul droit est d'invoquer le
# service `api`, accordé au niveau du service par le module `pubsub` (INF-09).
resource "google_service_account" "pubsub_pusher" {
  project      = var.project_id
  account_id   = "delonghi-pubsub-pusher"
  display_name = "Delonghi — pousseur Pub/Sub vers la route de déclenchement"
}
