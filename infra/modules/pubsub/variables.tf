variable "project_id" {
  type = string
}

variable "region" {
  type = string
}

variable "api_url" {
  description = "Base URL of the api Cloud Run service, used as the push endpoint."
  type        = string
}

variable "trigger_audience" {
  description = "Constant OIDC audience both the subscription and the API use (API-06)."
  type        = string
}

variable "pusher_service_account_email" {
  description = "API-06: the only caller the trigger route accepts."
  type        = string
}

variable "api_service_name" {
  description = "Name of the api Cloud Run service, to scope the invoker binding."
  type        = string
}
