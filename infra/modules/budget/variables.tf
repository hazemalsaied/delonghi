variable "billing_account_id" {
  type = string
}

variable "project_id" {
  type = string
}

variable "budget_amount_eur" {
  type = number
}

variable "notification_channels" {
  type    = list(string)
  default = []
}
