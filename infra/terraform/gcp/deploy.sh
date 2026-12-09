#!/usr/bin/env bash
# Build both images with Cloud Build (no local Docker needed), then apply Terraform.
# Usage: ./deploy.sh            (run from infra/terraform/gcp, after `terraform init`)
set -euo pipefail

cd "$(dirname "$0")"
REPO_ROOT="$(cd ../../.. && pwd)"
PROJECT_ID="$(sed -n 's/^project_id *= *"\(.*\)"/\1/p' terraform.tfvars)"
REGION="$(sed -n 's/^region *= *"\(.*\)"/\1/p' terraform.tfvars)"
REGION="${REGION:-asia-south1}"
TAG="$(git -C "$REPO_ROOT" rev-parse --short HEAD)"

echo "1/3 Registry, APIs and secrets"
terraform apply -auto-approve \
  -target=google_project_service.apis \
  -target=google_artifact_registry_repository.images

REGISTRY="${REGION}-docker.pkg.dev/${PROJECT_ID}/hospitalops"

echo "2/3 Building images ($TAG) with Cloud Build"
for svc in backend frontend; do
  gcloud builds submit "$REPO_ROOT/$svc" --project "$PROJECT_ID" \
    --config "$REPO_ROOT/infra/cloudbuild/image.yaml" \
    --substitutions "_IMAGE=${REGISTRY}/${svc}:${TAG},_TARGET=production"
done

echo "3/3 Deploying Cloud Run services"
terraform apply -auto-approve -var="image_tag=${TAG}"
terraform output app_url
