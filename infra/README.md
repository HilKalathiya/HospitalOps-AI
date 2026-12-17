# Infrastructure

| Path | What it is |
|---|---|
| `terraform/gcp/` | Terraform for Google Cloud: Artifact Registry, Secret Manager, two Cloud Run services (backend API, frontend nginx). |
| `cloudbuild/image.yaml` | Cloud Build config used by `deploy.sh` to build and push each image. |
| `cloudbuild/ci.yaml` | CI on Google Cloud Build: backend ruff + pytest, frontend lint/build/tests, Terraform fmt/validate. Run with `gcloud builds submit . --config infra/cloudbuild/ci.yaml`. |
| `../scripts/check.sh` | The same checks locally, before pushing. |

Local development still uses `docker-compose.yml` at the repository root.

## Architecture on GCP

```
Browser ──► Cloud Run: hospitalops-frontend (nginx)
              ├─ serves the React build
              └─ /api/* ──► Cloud Run: hospitalops-backend (FastAPI)
                                ├─ MongoDB Atlas (free M0)   [MONGODB_URI secret]
                                ├─ Redis (optional, e.g. Upstash) [REDIS_URL secret]
                                └─ Groq API (optional)       [GROQ_API_KEY secret]
```

The frontend proxies `/api`, so the browser sees one origin: no CORS setup, and the refresh-token cookie stays first-party (`Secure`, `SameSite=Lax`).

Both services scale to zero, so an idle demo costs close to nothing within Cloud Run's free tier. Check current GCP pricing before relying on that.

## Deploy (first time)

Step-by-step for Windows, including seeding Atlas: [`docs/deploy-gcp-windows.md`](../docs/deploy-gcp-windows.md).

Prerequisites: a GCP project with billing enabled, `gcloud` and `terraform` installed, and a free MongoDB Atlas cluster.

1. **MongoDB Atlas.** Create an M0 cluster and a database user. Under Network Access, allow `0.0.0.0/0`, because Cloud Run has no fixed outbound IP unless you add a NAT. Copy the `mongodb+srv://` connection string.
2. **Sign in.**
   ```bash
   gcloud auth login
   gcloud auth application-default login
   gcloud config set project <project-id>
   ```
3. **Configure.**
   ```bash
   cd infra/terraform/gcp
   cp terraform.tfvars.example terraform.tfvars   # fill in project_id, mongodb_uri, optional groq_api_key
   terraform init
   ```
4. **Seed data.** From `backend/`, with `MONGODB_URI` set to the Atlas string: `python scripts/seed_operational_data.py --reset`. Without it the dashboard is empty.
5. **Deploy.** `./deploy.sh` enables the APIs, creates the registry, builds both images with Cloud Build, then applies everything and prints `app_url`.

To redeploy after a code change, run `./deploy.sh` again. Images are tagged with the git commit.

## Notes and limits

- **Demo accounts.** With `seed_demo_users = true`, the public demo logins (`admin@hospitalops.local`, …) exist. Anyone with the URL can sign in as admin. Set it to `false` for anything beyond a portfolio demo, then create real users.
- **JWT secret.** Terraform generates the secret and stores it in Secret Manager. The backend refuses to start in production with the default dev secret.
- **Knowledge base.** Cloud Run disks are wiped on restart. `SEED_KNOWLEDGE_ON_STARTUP=true` re-loads the synthetic SOPs when the vector store is empty. Documents uploaded through the UI are lost on restart; a managed vector DB or a mounted volume would fix that.
- **Redis.** Without `redis_url`, sessions and rate limits are kept in memory and the backend is capped at one instance.
- **Background monitor.** Cloud Run throttles CPU between requests, so the background loop is off. Use "Investigate now", or call `POST /api/v1/investigations/run` from Cloud Scheduler.
- **Live feed.** The WebSocket at `/api/v1/live/ws` is in-process. Without Redis the backend runs one instance, so every browser gets every event. Cloud Run closes a request after its 300 s timeout; the browser reconnects on its own.
- **Background jobs.** Without `redis_url` there is no worker: the backend runs simulation and optimizer jobs itself, which is fine at demo load. With Redis, run `python -m app.worker` as a separate Cloud Run service or job.
- **Ollama.** Ollama is local-only. In the cloud, use `llm_provider = "groq"` or `mock`.
- **State.** Terraform state is local. Use the commented GCS backend in `versions.tf` for shared state.

## Why not GitHub Actions

GitHub Actions is not available on this account, so CI runs on Google Cloud Build (`cloudbuild/ci.yaml`) or locally (`scripts/check.sh`). The repository is still hosted on GitHub.
