terraform {
  required_version = ">= 1.6"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 5.0"
    }
    google-beta = {
      source  = "hashicorp/google-beta"
      version = "~> 5.0"
    }
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}

provider "google-beta" {
  project = var.project_id
  region  = var.region
}

# INF-01: every GCP resource used by the project is enabled and described here.
locals {
  required_services = [
    "run.googleapis.com",
    "firestore.googleapis.com",
    "pubsub.googleapis.com",
    "cloudscheduler.googleapis.com",
    "secretmanager.googleapis.com",
    "artifactregistry.googleapis.com",
    "firebase.googleapis.com",
    "firebasehosting.googleapis.com",
    "identitytoolkit.googleapis.com",
    "storage.googleapis.com",
    "billingbudgets.googleapis.com",
    "cloudbilling.googleapis.com",
  ]
}

resource "google_project_service" "required" {
  for_each = toset(local.required_services)
  project  = var.project_id
  service  = each.value

  disable_dependent_services = false
  disable_on_destroy         = false
}

module "iam" {
  source     = "./modules/iam"
  project_id = var.project_id

  depends_on = [google_project_service.required]
}

module "storage" {
  source     = "./modules/storage"
  project_id = var.project_id
  region     = var.region

  runs_bucket_name = var.runs_bucket_name
  demo_bucket_name = var.demo_bucket_name

  api_service_account_email    = module.iam.api_service_account_email
  worker_service_account_email = module.iam.worker_service_account_email

  depends_on = [google_project_service.required]
}

module "firestore" {
  source     = "./modules/firestore"
  project_id = var.project_id
  region     = var.region

  depends_on = [google_project_service.required]
}

module "pubsub" {
  source     = "./modules/pubsub"
  project_id = var.project_id
  region     = var.region

  # ADR-031 : les souscriptions push visent la route interne de l'API, d'où la
  # dépendance sur le module `run` (l'URL du service et son nom).
  api_url                      = module.run.api_url
  api_service_name             = module.run.api_service_name
  trigger_audience             = var.trigger_audience
  pusher_service_account_email = module.iam.pubsub_pusher_service_account_email

  depends_on = [google_project_service.required]
}

module "artifact_registry" {
  source     = "./modules/artifact_registry"
  project_id = var.project_id
  region     = var.region

  depends_on = [google_project_service.required]
}

module "secrets" {
  source     = "./modules/secrets"
  project_id = var.project_id

  api_service_account_email    = module.iam.api_service_account_email
  worker_service_account_email = module.iam.worker_service_account_email

  depends_on = [google_project_service.required]
}

module "run" {
  source      = "./modules/run"
  project_id  = var.project_id
  region      = var.region
  environment = var.environment

  api_image     = var.api_image
  worker_image  = var.worker_image
  worker_memory = var.worker_memory

  api_service_account_email    = module.iam.api_service_account_email
  worker_service_account_email = module.iam.worker_service_account_email

  runs_bucket_name = module.storage.runs_bucket_name

  # API-06 : ce que la route de déclenchement accepte comme appelant et comme audience.
  trigger_audience                   = var.trigger_audience
  pubsub_pusher_service_account_email = module.iam.pubsub_pusher_service_account_email

  # CFG-06 : les conteneurs reçoivent la référence du secret, jamais sa valeur.
  model_secret_ids = {
    DEEPSEEK_API_KEY     = module.secrets.secret_ids["deepseek-api-key"]
    LANGFUSE_PUBLIC_KEY  = module.secrets.secret_ids["langfuse-public-key"]
    LANGFUSE_SECRET_KEY  = module.secrets.secret_ids["langfuse-secret-key"]
  }

  depends_on = [google_project_service.required]
}

module "scheduler" {
  source     = "./modules/scheduler"
  project_id = var.project_id
  region     = var.region

  scheduler_service_account_email = module.iam.scheduler_service_account_email
  worker_generation_job_name      = module.run.worker_job_names["generation"]

  depends_on = [google_project_service.required]
}

module "firebase" {
  source     = "./modules/firebase"
  project_id = var.project_id

  depends_on = [google_project_service.required]
}

module "budget" {
  source = "./modules/budget"

  billing_account_id    = var.billing_account_id
  project_id            = var.project_id
  budget_amount_eur     = var.budget_amount_eur
  notification_channels = var.alert_notification_channels

  depends_on = [google_project_service.required]
}
