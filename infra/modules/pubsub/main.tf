# INF-02: one topic per event of SPEC.md §15 (EVT-01).
locals {
  topics = [
    "ingestion-requested",   # ingestion.requested
    "step-completed",        # step.completed
    "analysis-completed",    # analysis.completed
    "analysis-validated",    # analysis.validated
    "generation-requested",  # generation.requested
    "book-ingested",         # book.ingested
    "book-updated",          # book.updated
  ]
}

resource "google_pubsub_topic" "topics" {
  for_each = toset(local.topics)
  project  = var.project_id
  name     = each.value
}

# ADR-031 / API-06 : seules les deux événements qui démarrent un worker ont une
# souscription push. Elle vise la route interne de l'API, qui traduit l'événement
# en un appel `jobs:run` — un Cloud Run Job ne peut pas être la cible directe d'un
# push, qui exige un endpoint HTTP.
#
# Les autres topics du §15 restent sans souscription : ce sont des événements
# d'observation, que rien ne consomme aujourd'hui.
locals {
  triggering = {
    "ingestion-requested"  = "ingestion.requested"
    "generation-requested" = "generation.requested"
  }
}

# Le compte de service dont Pub/Sub signe le jeton OIDC vit dans le module `iam`
# (et non ici) : `run` doit connaître son adresse pour la vérifier, et `pubsub` a
# besoin de l'URL de `run` — les créer ici formerait un cycle entre les modules.

resource "google_pubsub_subscription" "triggers" {
  for_each = local.triggering

  project = var.project_id
  name    = "${each.key}-trigger"
  topic   = google_pubsub_topic.topics[each.key].name

  push_config {
    push_endpoint = "${var.api_url}/internal/pubsub/${each.value}"

    oidc_token {
      service_account_email = var.pusher_service_account_email
      # Audience constante, et non l'URL : le service ne peut pas se référencer
      # lui-même en Terraform. L'API vérifie exactement cette valeur (API-06).
      audience = var.trigger_audience
    }
  }

  # Le déclenchement est idempotent (API-06), donc une nouvelle livraison est sans
  # danger ; ce délai laisse le temps au job de démarrer avant une reprise.
  ack_deadline_seconds       = 60
  message_retention_duration = "86400s"

  retry_policy {
    minimum_backoff = "10s"
    maximum_backoff = "600s"
  }
}

# NFR-21 : la route de déclenchement n'est pas publique. Seul ce compte de service
# peut invoquer le service Cloud Run de l'API par cette voie.
resource "google_cloud_run_v2_service_iam_member" "pubsub_pusher_invoker" {
  project  = var.project_id
  location = var.region
  name     = var.api_service_name
  role     = "roles/run.invoker"
  member   = "serviceAccount:${var.pusher_service_account_email}"
}
