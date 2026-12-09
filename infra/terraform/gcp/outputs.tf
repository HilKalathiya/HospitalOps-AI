output "app_url" {
  description = "Open this in a browser."
  value       = google_cloud_run_v2_service.frontend.uri
}

output "backend_url" {
  description = "API base (also reachable through the app URL at /api)."
  value       = google_cloud_run_v2_service.backend.uri
}

output "registry" {
  description = "Artifact Registry path used by deploy.sh."
  value       = local.registry
}
