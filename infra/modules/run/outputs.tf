output "api_url" {
  value = google_cloud_run_v2_service.api.uri
}

output "worker_job_names" {
  description = "ARCH-41: one name per worker job, keyed by sequence (\"analysis\"/\"generation\")."
  value       = { for k, job in google_cloud_run_v2_job.worker : k => job.name }
}

output "api_service_name" {
  description = "Name of the api service, used to scope the Pub/Sub pusher's invoker binding (API-06)."
  value       = google_cloud_run_v2_service.api.name
}
