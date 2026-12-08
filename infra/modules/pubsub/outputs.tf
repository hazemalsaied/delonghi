output "topic_names" {
  description = "Event name (SPEC.md §15) to Pub/Sub topic name."
  value       = { for t in local.topics : t => google_pubsub_topic.topics[t].name }
}

output "trigger_subscription_names" {
  value = { for k, s in google_pubsub_subscription.triggers : k => s.name }
}
