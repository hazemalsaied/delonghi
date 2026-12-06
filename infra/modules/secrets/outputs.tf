output "secret_ids" {
  value = { for s in local.secret_ids : s => google_secret_manager_secret.secrets[s].secret_id }
}
