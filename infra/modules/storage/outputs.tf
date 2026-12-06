output "runs_bucket_name" {
  value = google_storage_bucket.runs.name
}

output "demo_bucket_name" {
  value = google_storage_bucket.demo_exports.name
}
