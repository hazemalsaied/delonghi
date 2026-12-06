# INF-04: the api and worker images are distinct, but share one repository.
resource "google_artifact_registry_repository" "images" {
  project       = var.project_id
  location      = var.region
  repository_id = "delonghi"
  description   = "Container images for the api and worker services."
  format        = "DOCKER"
}
