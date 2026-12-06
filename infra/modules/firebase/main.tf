# UI-02: the front-end is hosted on Firebase Hosting.
#
# INF-02 lists Firebase Authentication as its own resource category: the Identity
# Platform project configuration below is that resource. Its specific sign-in
# providers (email/password, Google...) are still enabled by hand in the Firebase
# console: Terraform's support for configuring individual Identity Platform
# sign-in methods is limited and not covered here — see infra/README.md.

resource "google_firebase_project" "default" {
  provider = google-beta
  project  = var.project_id
}

resource "google_firebase_hosting_site" "default" {
  provider = google-beta
  project  = var.project_id
  site_id  = "${var.project_id}-hosting"

  depends_on = [google_firebase_project.default]
}

resource "google_identity_platform_config" "default" {
  provider = google-beta
  project  = var.project_id

  depends_on = [google_firebase_project.default]
}
