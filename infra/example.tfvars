# Copy to terraform.tfvars (gitignored) and fill in real values before `terraform
# plan`. Never commit real project/billing ids or bucket names derived from them if
# they are considered sensitive by your organization.

project_id         = "delonghi-prod"
region             = "europe-west1"
environment        = "production"
runs_bucket_name   = "delonghi-prod-runs"
demo_bucket_name   = "delonghi-prod-demo"
billing_account_id = "012345-6789AB-CDEF01"
budget_amount_eur  = 20
worker_memory      = "4Gi"

api_image    = "europe-west1-docker.pkg.dev/delonghi-prod/delonghi/api:latest"
worker_image = "europe-west1-docker.pkg.dev/delonghi-prod/delonghi/worker:latest"

alert_notification_channels = []
