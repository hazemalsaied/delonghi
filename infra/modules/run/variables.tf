variable "project_id" {
  type = string
}

variable "region" {
  type = string
}

variable "environment" {
  type = string
}

variable "api_image" {
  type = string
}

variable "worker_image" {
  type = string
}

variable "worker_memory" {
  type = string
}

variable "api_service_account_email" {
  type = string
}

variable "worker_service_account_email" {
  type = string
}

variable "runs_bucket_name" {
  type = string
}

# CFG-06 : nom de variable d'environnement -> identifiant du secret Secret Manager.
# Les noms de gauche sont ceux que lisent les adaptateurs de fournisseurs
# (`DEEPSEEK_API_KEY`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`) ; seule la
# référence transite par Terraform, jamais la valeur.
variable "model_secret_ids" {
  description = "Mapping env var name -> Secret Manager secret id (CFG-06)."
  type        = map(string)
  default     = {}
}

variable "trigger_audience" {
  description = "Constant OIDC audience the trigger route verifies (API-06)."
  type        = string
}

variable "pubsub_pusher_service_account_email" {
  description = "API-06: the only caller the trigger route accepts."
  type        = string
}
