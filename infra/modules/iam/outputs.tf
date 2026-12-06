output "api_service_account_email" {
  value = google_service_account.api.email
}

output "worker_service_account_email" {
  value = google_service_account.worker.email
}

output "scheduler_service_account_email" {
  value = google_service_account.scheduler.email
}
