# NFR-01/NFR-02: a monthly budget (20 EUR by default) with alerts at 50%, 80% and
# 100% of the amount.

# The Cloud Billing Budgets API's budget_filter.projects expects "projects/{project
# NUMBER}", not the textual project id var.project_id is given as — this data
# source resolves the number Terraform needs.
data "google_project" "this" {
  project_id = var.project_id
}

resource "google_billing_budget" "monthly" {
  billing_account = var.billing_account_id
  display_name    = "delonghi-monthly-budget"

  budget_filter {
    projects = ["projects/${data.google_project.this.number}"]
  }

  amount {
    specified_amount {
      currency_code = "EUR"
      units         = tostring(var.budget_amount_eur)
    }
  }

  threshold_rules {
    threshold_percent = 0.5
  }
  threshold_rules {
    threshold_percent = 0.8
  }
  threshold_rules {
    threshold_percent = 1.0
  }

  all_updates_rule {
    monitoring_notification_channels = var.notification_channels
    disable_default_iam_recipients   = false
  }
}
