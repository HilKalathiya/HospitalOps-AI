variable "project_id" {
  description = "GCP project ID to deploy into."
  type        = string
}

variable "region" {
  description = "Region for Cloud Run and Artifact Registry. asia-south1 = Mumbai."
  type        = string
  default     = "asia-south1"
}

variable "image_tag" {
  description = "Tag of the images pushed by deploy.sh (usually the git commit SHA)."
  type        = string
  default     = "latest"
}

variable "mongodb_uri" {
  description = "MongoDB connection string, e.g. a free MongoDB Atlas M0 cluster (mongodb+srv://...)."
  type        = string
  sensitive   = true
}

variable "mongodb_database" {
  description = "Database name inside the cluster."
  type        = string
  default     = "hospitalops"
}

variable "redis_url" {
  description = "Optional Redis URL (redis:// or rediss://). Empty = in-memory fallback, which limits the backend to one instance."
  type        = string
  default     = ""
  sensitive   = true
}

variable "llm_provider" {
  description = "mock (no key, rule-based), groq, or openai_compatible."
  type        = string
  default     = "mock"

  validation {
    condition     = contains(["mock", "groq", "openai_compatible"], var.llm_provider)
    error_message = "llm_provider must be mock, groq or openai_compatible (Ollama is local-only)."
  }
}

variable "groq_api_key" {
  description = "Groq API key (free tier). Required when llm_provider = groq."
  type        = string
  default     = ""
  sensitive   = true
}

variable "seed_demo_users" {
  description = "Create the demo accounts (public passwords). Keep true for a portfolio demo, false for anything real."
  type        = bool
  default     = true
}

variable "backend_max_instances" {
  description = "Upper bound on backend instances when a real Redis is configured."
  type        = number
  default     = 2
}

variable "alert_webhook_url" {
  description = "Optional Slack/Teams incoming webhook for new alerts."
  type        = string
  default     = ""
  sensitive   = true
}
