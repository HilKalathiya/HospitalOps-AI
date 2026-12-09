terraform {
  required_version = ">= 1.6"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }

  # State is local by default. For a team, move it to a GCS bucket:
  # backend "gcs" { bucket = "<your-state-bucket>"  prefix = "hospitalops" }
}

provider "google" {
  project = var.project_id
  region  = var.region
}
