output "api_url" {
  description = "Public URL of the api Cloud Run service."
  value       = module.run.api_url
}

output "worker_job_names" {
  description = "ARCH-41: the two worker Cloud Run Jobs (sequence A and sequence B); `generation` is also the one invoked by Cloud Scheduler to resume scheduled steps (SCH-05)."
  value       = module.run.worker_job_names
}

output "runs_bucket_name" {
  value = module.storage.runs_bucket_name
}

output "demo_bucket_name" {
  value = module.storage.demo_bucket_name
}

output "artifact_registry_repository_url" {
  value = module.artifact_registry.repository_url
}

output "pubsub_topic_names" {
  value = module.pubsub.topic_names
}

output "secret_ids" {
  description = "Secret Manager secret ids (CFG-06); values are set manually, never by Terraform."
  value       = module.secrets.secret_ids
}

output "firebase_hosting_default_url" {
  value = module.firebase.hosting_default_url
}
