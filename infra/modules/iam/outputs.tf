output "api_service_account_email" {
  value = google_service_account.api.email
}

output "worker_service_account_email" {
  value = google_service_account.worker.email
}

output "scheduler_service_account_email" {
  value = google_service_account.scheduler.email
}

output "pubsub_pusher_service_account_email" {
  description = "API-06: the only caller the trigger route accepts."
  value       = google_service_account.pubsub_pusher.email
}
