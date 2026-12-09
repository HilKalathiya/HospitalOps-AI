# Deploy HospitalOps AI to Google Cloud (from Windows)

You end up with two Cloud Run services (frontend and API), a free MongoDB Atlas database, and a public URL.
All the cloud setup is Terraform code in `infra/terraform/gcp/`. You run one script.

Time: about an hour the first time, most of it waiting for installs and builds.

## 0. What you need

| Thing | Why | Cost |
|---|---|---|
| Google Cloud account with billing enabled | Cloud Run, Cloud Build, Artifact Registry, Secret Manager | Google asks for a card even for free-tier use. Set a budget alert (step 1). |
| MongoDB Atlas account | The database | Free M0 cluster |
| Groq API key (optional) | Real LLM answers in the copilot | Free tier |
| Git for Windows | Gives you **Git Bash**, which runs `deploy.sh` | Free |

## 1. Google Cloud project

1. Go to https://console.cloud.google.com and create a project, e.g. `hospitalops-demo`. Note the **project ID** (it can differ from the name).
2. Billing → link a billing account to the project.
3. Billing → Budgets & alerts → create a small budget for this project with an email alert, so a mistake cannot surprise you.

## 2. MongoDB Atlas (free)

1. https://cloud.mongodb.com → create a free **M0** cluster. Pick a region close to `asia-south1` (Mumbai).
2. Database Access → add a database user with a password (letters and digits only avoids URL-escaping trouble).
3. Network Access → add `0.0.0.0/0`. Cloud Run has no fixed outbound IP, so it cannot be allow-listed by IP. The user/password is the protection.
4. Connect → Drivers → copy the `mongodb+srv://...` string and put your password in it.

## 3. Install the tools (PowerShell)

```powershell
winget install Google.CloudSDK
winget install Hashicorp.Terraform
```

Close and reopen the terminal, then check:

```powershell
gcloud --version
terraform -version
```

## 4. Sign in to Google Cloud

```powershell
gcloud auth login
gcloud auth application-default login
gcloud config set project YOUR-PROJECT-ID
```

The second command is what Terraform uses.

## 5. Put the hospital data into Atlas

The cloud backend starts with an empty database. Seed the synthetic hospital once, from your PC
(PowerShell, in the repo folder, with the backend's Python environment active):

```powershell
cd backend
$env:MONGODB_URI = "mongodb+srv://USER:PASSWORD@cluster0.xxxxx.mongodb.net/?retryWrites=true&w=majority"
python scripts/seed_operational_data.py --reset
Remove-Item Env:MONGODB_URI
cd ..
```

Demo users and the SOP documents are created by the backend itself on first start.

## 6. Fill in the settings

```powershell
cd infra/terraform/gcp
copy terraform.tfvars.example terraform.tfvars
notepad terraform.tfvars
```

Set at least:

```hcl
project_id  = "YOUR-PROJECT-ID"
region      = "asia-south1"
mongodb_uri = "mongodb+srv://USER:PASSWORD@cluster0.xxxxx.mongodb.net/?retryWrites=true&w=majority"
seed_demo_users = true          # demo logins on the login page
# llm_provider = "groq"
# groq_api_key = "gsk_..."
```

`terraform.tfvars` is git-ignored. Never commit it: it holds your database password.

Then:

```powershell
terraform init
```

## 7. Deploy

Open **Git Bash** (Start menu), then:

```bash
cd "/e/D/study/HospitalOPs AI/infra/terraform/gcp"
./deploy.sh
```

It does three things and prints progress for each:

1. Enables the Google APIs and creates the image registry.
2. Builds the backend and frontend images on Cloud Build (your PC does not need Docker).
3. Creates the secrets and both Cloud Run services, then prints `app_url`.

Open `app_url`, sign in with a demo account, and check the dashboard shows numbers.

To redeploy after code changes: commit, then run `./deploy.sh` again.

## 8. If something fails

| Symptom | Fix |
|---|---|
| `PERMISSION_DENIED` or "API not enabled" in step 1 | Billing is not linked to the project, or you set the wrong project ID. |
| `could not find default credentials` | Run `gcloud auth application-default login` again. |
| Build step fails | Open the log link gcloud prints. Most often a missing file or a network blip; rerun `./deploy.sh`. |
| Site opens but the dashboard is empty or errors | Step 5 was skipped, or Atlas Network Access does not allow `0.0.0.0/0`. Logs: Cloud Run → hospitalops-backend → Logs. |
| Backend will not start: JWT secret | Terraform creates it; make sure you ran the full `./deploy.sh`, not only step 1. |

## 9. Turning it off

```powershell
cd infra/terraform/gcp
terraform destroy
```

Both services scale to zero when idle, so leaving it up for a portfolio link usually costs little. Check the billing page after the first week.

## After it works

Update your resume and forms: you then have a real GCP + Terraform deployment. Until then, answer No.
