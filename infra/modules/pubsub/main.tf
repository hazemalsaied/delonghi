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
