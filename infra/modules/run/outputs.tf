output "api_url" {
  value = google_cloud_run_v2_service.api.uri
}

output "worker_job_names" {
  description = "ARCH-41: one name per worker job, keyed by sequence (\"analysis\"/\"generation\")."
  value       = { for k, job in google_cloud_run_v2_job.worker : k => job.name }
}
