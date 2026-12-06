variable "project_id" {
  type = string
}

variable "region" {
  type = string
}

variable "scheduler_service_account_email" {
  type = string
}

variable "worker_generation_job_name" {
  description = "ARCH-41/ARCH-44: the worker-generation job, the only one Cloud Scheduler resumes (SCH-05 is about sequence B's scheduled steps, never sequence A's)."
  type        = string
}
