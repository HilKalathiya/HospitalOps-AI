# HospitalOps AI

**Decision support for hospital operations teams: live bed and ward capacity, admission and ICU demand forecasts, what-if simulation, and a mixed-integer optimizer that plans surge beds and equipment.** It advises operations staff and never makes clinical decisions.

**Status:** 37 build steps shipped. All 525 backend tests pass (including 38 operational rule engine tests, 44 event-driven architecture and 110 multi-agent tests), 30 frontend unit tests pass, and the production build is clean. Milestone 6, Chunk 6.2 (Real-Time Event Processing & Operational Rule Engine) is fully completed and verified.

A 40-page technical guide to the codebase is in [`docs/HospitalOps_AI_Technical_Interview_Study_Manual.md`](docs/HospitalOps_AI_Technical_Interview_Study_Manual.md).

---

## What it does

| Area | What is built |
|---|---|
| **Operations data** | MongoDB data model, JWT authentication with role-based access, patient and admission APIs, bed and resource management |
| **Historical data** | Ingestion pipelines for Hero DMC daily admissions, NHSN HRD weekly ICU capacity, and MIMIC-IV |
| **Forecasting** | Baselines, ARIMA, Prophet and LSTM with Monte Carlo dropout intervals. A walk-forward evaluation engine picks the winner on validation MAE and keeps held-out test metrics separate, and every run is tracked in MLflow |
| **Forecast API and dashboard** | Daily admissions (1–30 days) and weekly ICU occupancy (1–8 weeks), with model provenance and run inspection. Occupancy-rate forecasts are refused unless matching capacity data exists |
| **What-if simulation** | Admission surges, bed-capacity changes and equipment bottlenecks, compared side by side against a baseline |
| **Resource optimization** | A MILP solved with HiGHS (`scipy.optimize.milp`) that allocates surge beds and movable equipment across departments over a 30-day horizon in under 50 ms. An independent validator checks every solution, and the plan is compared against doing nothing |
| **Optimization review & explanation** | Evidence-based recommendation explanations with multi-criteria objective deconstruction, department and equipment allocation rationales, binding constraint diagnostics, and a plan review workspace with human approval before action |
| **Decision intelligence** | Unified simulation and optimization workspace (`/decision`) featuring a 3-way cross-workflow matrix (Baseline vs. Simulation vs. Optimization), automatic demand/bottleneck parameter derivation, and run provenance tracking |
| **RAG Knowledge & Retrieval** | 10-stage document ingestion pipeline (PDF, DOCX, MD, TXT, HTML) with PHI quarantine, structure-aware chunking, persistent ChromaDB vector storage, semantic search with RBAC, and token-budget context assembly (`[S1]`, `[S2]`) |
| **RAG Answer Generation** | Grounded operational question answering with citation validation, 1-shot retry on hallucinated markers, non-clinical safety guardrails (`OUT_OF_SCOPE`), and interactive React workspace (`/knowledge`) |
| **RAG Knowledge Assistant** | Dedicated full-screen operational assistant (`/knowledge/assistant`) with XSS-safe markdown rendering, bidirectional citation linking, dual-tier evidence inspector, token accounting, and in-memory tab-local session history |
| **Agentic AI & Operations Analyst** | First bounded autonomous agent (`hospital_operations_analyst`) with 5 read-only tools across Knowledge, Forecasts, Simulations, and Optimizations, clinical scope guardrails, duplicate-call loop prevention, and interactive Agent Workbench (`/agents`) |
| **Tool Schemas & Contracts** | Standardized, typed machine-readable tool contracts with dual pre/post Pydantic validation, Draft 2020-12 JSON Schema generation, OpenAI function calling export, semver tracking, permission-filtered tool discovery, and interactive UI schema inspector (`AgentToolsModal`) |
| **Agent Orchestration Engine** | Controlled sequential orchestration lifecycle (14 state tracker), structured task planning, safe tool coordinator with loop prevention, evidence collector with domain classification, citation verification, and execution trace API (`/api/v1/agents/traces/{id}`) |
| **Agent State Management** | Persistent session scoping (`agent_sessions`), chronological message turns (`agent_messages`), bounded context reconstruction with token budgeting, and multi-turn conversational continuity |
| **Agent Memory & Preferences** | User-approved persistent operational memory (`agent_memories`), deterministic healthcare safety & anti-injection validation, candidate extraction, approval/supersession lifecycle, and dedicated preferences workspace (`AgentMemoryModal`) |
| **Planned** | Multi-agent coordination, specialized cross-functional workflows, and human-in-the-loop operational committee orchestration |

Everything is advisory. The system never writes to live bed, patient, admission or equipment records.

<details>
<summary><b>Build progress, step by step</b></summary>

| Step | Description | Status |
|---|---|---|
| 1.1 | MongoDB Data Model & Persistence Layer | ✅ Complete |
| 1.2 | Authentication + RBAC | ✅ Complete |
| 1.3 | Patient + Admission APIs | ✅ Complete |
| 1.4 | Bed + Resource Management | ✅ Complete |
| 1.5 | Historical Dataset Ingestion (Hero DMC, NHSN & MIMIC-IV) | ✅ Complete |
| 1.6 | Hospital Operations Dashboard | ✅ Complete |
| 2.1 | Data / ML Pipeline Foundation | ✅ Complete |
| 2.2 | Baseline Forecasting Models | ✅ Complete |
| 2.3 | ARIMA + Prophet Statistical Forecasting | ✅ Complete |
| 2.4 | Deep Learning Forecasting (LSTM / Temporal Networks) | ✅ Complete |
| 2.5 | Model Evaluation & Selection Engine | ✅ Complete |
| 2.6 | MLflow Experiment Tracking & Registry Integration | ✅ Complete |
| 2.7 | Forecasting API | ✅ Complete |
| 2.8 | Forecast Dashboard | ✅ Complete |
| 3.1 | What-if Simulation Engine | ✅ Complete |
| 3.2 | Scenario Comparison & Simulation UI | ✅ Complete |
| 3.3 | Resource Optimization Engine (MIP) | ✅ Complete |
| 3.4 | Optimization UI & Plan Review | ✅ Complete |
| 3.5 | Unified Simulation & Optimization Workspace | ✅ Complete |
| 4.1 | Document Ingestion Pipeline — RAG Knowledge Foundation | ✅ Complete |
| 4.2 | Semantic Vector Search & Knowledge Retrieval Engine | ✅ Complete |
| 4.3 | Retrieval API — RAG Context Retrieval & Assembly Layer | ✅ Complete |
| 4.4 | RAG Answer Generation — Grounded Operational QA | ✅ Complete |
| 4.5 | RAG UI — Dedicated Hospital Knowledge Assistant Workspace | ✅ Complete |
| 5.1 | First Agent: Hospital Operations Analyst Agent | ✅ Complete |
| 5.2 | Tool Schemas & Standardized Tool Contracts | ✅ Complete |
| 5.3 | Agent Orchestration Engine | ✅ Complete |
| 5.4 | Agent State Management & Conversation Continuity | ✅ Complete |
| 5.5 | Agent Memory & Cross-Session Intelligence | ✅ Complete |
| 5.6.1 | Multi-Agent Architecture & Contracts | ✅ Complete |
| 5.6.2 | Specialist Agent Implementations | ✅ Complete |
| 5.6.3 | Multi-Agent Coordinator & Aggregator | ✅ Complete |
| 5.6.4 | Primary Agent Multi-Agent Integration | ✅ Complete |
| 5.6.5 | Multi-Agent REST API & Security Layer | ✅ Complete |
| 5.6.6 | Multi-Agent Decision UI & Transparency Panel | ✅ Complete |
| 5.6.7 | Multi-Agent End-to-End Verification & Final Acceptance | ✅ Complete |
| 6.1 | Event-Driven Architecture & Event System | ✅ Complete |
| 6.1.1 | Event System Hardening & Reliability Verification | ✅ Complete |
| 6.2 | Real-Time Event Processing & Operational Rule Engine | ✅ Complete |

</details>

---

## Technology Stack

| Layer | Technology |
|---|---|
| Frontend | React 18, TypeScript, Vite, Tailwind CSS |
| Backend | Python 3.11+, FastAPI, Pydantic v2, Uvicorn |
| Database | MongoDB (local Docker / Atlas in production) |
| Cache / Events | Redis |
| Infrastructure | Docker, Docker Compose |
| Testing | pytest (backend), Vitest (frontend, future) |
| Linting | Ruff (Python), ESLint (frontend) |

---

## Repository Structure

```
hospitalops-ai/
├── frontend/              React + TypeScript + Vite + Tailwind
├── backend/
│   ├── app/
│   │   ├── api/           Versioned REST routes (auth, patients, beds, forecast, simulations, optimization)
│   │   ├── core/          Config, security, logging, exceptions
│   │   ├── data_ingestion/ Hero DMC, NHSN HRD and MIMIC-IV pipelines
│   │   ├── ml/            Forecasting models, features, evaluation and MLflow tracking
│   │   ├── optimization/  MILP formulation, solver and validator
│   │   ├── services/      Business logic, including simulation
│   │   ├── repositories/  MongoDB data access
│   │   └── database/, models/, schemas/
│   ├── scripts/           Ingestion, benchmarking and model selection
│   └── tests/             pytest suite
├── docs/
│   ├── architecture/      Architecture and contracts
│   ├── decisions/         Architecture Decision Records (ADR-001 to ADR-007)
│   └── development/       Developer guides
├── agents/, rag/          Placeholders for step 4.1
├── docker-compose.yml     Local development environment
└── AGENTS.md              Engineering rules for this repository
```

---

## Prerequisites

- **Docker Desktop** (v24+) and Docker Compose V2
- **Python 3.11+** (for local backend development without Docker)
- **Node.js 20+** and **npm 10+** (for local frontend development without Docker)
- **Git**

---

## Quick Start (Docker — Recommended)

### 1. Clone and configure

```bash
git clone https://github.com/HilKalathiya/HospitalOps-AI.git
cd HospitalOps-AI

# Copy and configure environment
cp .env.example .env
# Edit .env if needed — the defaults work for local Docker development
```

> **Windows note**: Use `copy .env.example .env` in Command Prompt, or
> `Copy-Item .env.example .env` in PowerShell.

### 2. Start all services

```bash
docker compose up --build
```

Services will be available at:

| Service | URL |
|---|---|
| Frontend (React) | http://localhost:5173 |
| Backend (FastAPI) | http://localhost:8000 |
| API docs (Swagger) | http://localhost:8000/docs |
| MongoDB | localhost:27017 |
| Redis | localhost:6379 |

---

## Turning on a real LLM (Groq or Ollama)

By default the agents use a deterministic rule-based planner (`LLM_PROVIDER=mock`), so tests and CI need no network or key. To use a real model, set these in `.env`:

| Option | Settings | Notes |
|---|---|---|
| Groq (free tier) | `LLM_PROVIDER=groq`, `GROQ_API_KEY=<key from console.groq.com>` | Default model `llama-3.3-70b-versatile`. Free-tier rate limits apply; short 429 waits are retried once. |
| Ollama (local) | `LLM_PROVIDER=ollama`, then `ollama pull llama3.1:8b` | No key, runs on your machine. In Docker the backend reaches it at `host.docker.internal`. |
| Groq with local backup | `LLM_PROVIDER=groq`, `LLM_FALLBACK=ollama` | If Groq errors or is rate-limited, the same request goes to Ollama. |

Both go through one OpenAI-compatible client. The model only plans which tool to call and writes the answer. Numbers always come from the tools (live MongoDB data, forecasts, simulation, optimizer). If the model is unreachable mid-run, the agent falls back to the rule-based planner instead of failing. The copilot header shows which engine is active.

## Background worker

Simulations and optimizer solves from the Scenarios page run as background jobs: `POST /api/v1/jobs/{simulation|optimization}` returns a job id at once, the `worker` service (`python -m app.worker`) runs it, and the browser gets a `job.finished` event over the live WebSocket (it also polls `GET /api/v1/jobs/{id}`). Every job is stored in the `jobs` collection; the worker re-queues jobs left RUNNING by a crashed worker. Without Redis, the API runs jobs itself in the background, so nothing else is needed for local development. `docker compose up` starts the worker.

## Monitoring agent and approvals

`POST /api/v1/investigations/run` (or **Investigate now** on the Approvals page) scans occupancy, admission trends and forecasts, picks the riskiest department, then runs forecast → simulation → optimizer and stores a PENDING recommendation. A manager approves, rejects or modifies it with a reason; the decision is written to `audit_logs` and the linked alert closes. Set `MONITORING_INTERVAL_MINUTES` to run the scan in the background and `ALERT_WEBHOOK_URL` to post alerts to Slack/Teams.

## Loading the demo SOP documents

`python backend/scripts/seed_knowledge.py` (or `docker compose exec backend python scripts/seed_knowledge.py`) loads six **synthetic** operational SOPs for a fictional hospital from `backend/seed/sop/`: bed escalation, surge activation, discharge planning, equipment allocation, staffing, and AI-recommendation governance. Re-running skips documents that are already loaded. Without an LLM key, answers quote the most relevant lines of the top source; with Groq or Ollama they are written by the model with citations.

If you indexed documents before this version, re-index them (`POST /api/v1/knowledge/documents/{id}/reindex`) because the offline embedder changed (v1.1).

## Docker Development Commands

### Start

```bash
docker compose up -d           # Start all services in background
docker compose up --build -d   # Rebuild images first, then start
docker compose up backend      # Start backend service only
```

### Stop

```bash
docker compose down            # Stop containers, preserve volumes
docker compose down -v         # Stop containers AND remove volumes (data loss)
```

### Rebuild

```bash
docker compose build --no-cache   # Full clean rebuild of all images
docker compose build backend      # Rebuild backend image only
docker compose build frontend     # Rebuild frontend image only
```

### View logs

```bash
docker compose logs               # All services, current logs
docker compose logs -f            # All services, follow (live tail)
docker compose logs backend       # Backend service only
docker compose logs -f frontend   # Frontend service, live tail
docker compose logs --tail=50 backend  # Last 50 lines of backend
```

### Check status

```bash
docker compose ps                  # Container status and health
```

Wait for all services to show `(healthy)` before making requests.

Expected healthy state:

```
NAME                      STATUS
hospitalops-backend       Up (healthy)
hospitalops-frontend      Up (healthy)
hospitalops-mongodb       Up (healthy)
hospitalops-redis         Up (healthy)
```

### Health check

```bash
curl http://localhost:8000/api/v1/health
```

Expected response:

```json
{
  "status": "ok",
  "app_name": "HospitalOps AI",
  "version": "0.1.0",
  "timestamp": "...",
  "chunk": "0.1 — Foundation"
}
```

---

## Frontend ↔ Backend Connectivity (Docker)

Inside the Docker network:

```
Browser → http://localhost:5173
                ↓
    Vite dev server (frontend container)
    /api requests proxied to → http://backend:8000
                ↓
    FastAPI (backend container)
```

The Vite proxy uses the Docker service name `backend` (not `localhost`) when running inside
Docker Compose. This is configured automatically via the `VITE_API_TARGET` environment variable
in `docker-compose.yml`.

---

## Local Development (Without Docker)

### Backend

```bash
cd backend

# Create and activate a virtual environment
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env — ensure MONGODB_URI and REDIS_URL point to running instances

# Start the development server
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Backend available at `http://localhost:8000`.
Swagger UI at `http://localhost:8000/docs`.

### Frontend

```bash
cd frontend

# Install dependencies
npm install

# Start the development server
npm run dev
```

Frontend available at `http://localhost:5173`.

The Vite proxy defaults to `http://localhost:8000` for the backend when `VITE_API_TARGET`
is not set.

---

## Running Tests

### Backend Tests

```bash
cd backend
.venv\Scripts\pytest tests/ -v       # Windows
# or
.venv/bin/pytest tests/ -v           # macOS/Linux
```

### Backend Lint

```bash
cd backend
.venv\Scripts\ruff check .           # Windows
```

### Frontend Build

```bash
cd frontend
npm run build
```

### Frontend Lint

```bash
cd frontend
npm run lint
```

### Machine Learning & Experiment Tracking Tests

```bash
cd backend
.venv\Scripts\pytest tests/test_ml/test_mlflow_tracking.py -v   # Windows
# or
.venv/bin/pytest tests/test_ml/test_mlflow_tracking.py -v       # macOS/Linux
```

---

## MLflow Experiment Tracking (Chunk 2.6)

HospitalOps AI integrates MLflow for experiment tracking and model registry capabilities behind a decoupled `ExperimentTracker` abstraction:
- **Local Store:** Default `sqlite:///backend/ml/mlflow.db` provides zero-config local development and fully supports the MLflow Model Registry (unlike deprecated file stores).
- **Separation of Metrics:** Strict separation between validation metrics (`val_mae`, `val_rmse`, `val_smape`, `val_mape`) and held-out test metrics (`test_mae`, etc.).
- **Privacy & Safety:** Sanitizes all logged parameters and artifacts to scrub PHI (patient IDs, MRNs, notes) and credentials (JWT keys, passwords).
- **Graceful Degradation:** If `MLFLOW_TRACKING_ENABLED=False` or the tracking server is unreachable, the system safely operates via `NullExperimentTracker` without crashing.

### Inspecting Local MLflow Runs

To view experiment runs and parameters in the MLflow UI:

```bash
cd backend
.venv\Scripts\mlflow ui --backend-store-uri sqlite:///backend/ml/mlflow.db --port 5000
```
---

## Forecasting API (Chunk 2.7)

HospitalOps AI exposes verified forecasting models, benchmark evaluation reports, and experiment runs through secure REST endpoints:
- `GET /api/v1/forecast/admissions`: Daily admissions forecasting (Hero DMC daily series), horizon 1–30 days. Resolves validation-winning model by default (`val_mae` from `model_selection_report.json`) with optional model override.
- `GET /api/v1/forecast/icu`: Weekly ICU capacity projections (NHSN HRD `icu_beds_occupied` weekly series), horizon 1–8 weeks. Strictly preserves weekly cadence and physical bed units.
- `GET /api/v1/forecast/occupancy`: Explicit guardrail returning HTTP 400 Bad Request to prevent fabricating occupancy without concurrent population-matched beds/census metrics.
- `GET /api/v1/forecast/benchmarks`: Filtered model-selection benchmarks, cleanly separating validation and held-out test splits.
- `GET /api/v1/forecast/runs`: Paginated historical experiment runs with artifact provenance and UTC timestamps.
- `GET /api/v1/forecast/runs/{run_id}`: Detailed run metadata, target info, metrics, and prediction arrays.

All forecasting endpoints require JWT authentication and `predictions.read` permission (ADMIN, OPERATIONS_MANAGER, DOCTOR).

---

## Forecast Dashboard (Chunk 2.8)

HospitalOps AI provides a production-grade forecasting dashboard (`/forecasts`) connected directly to backend forecasting APIs and the What-if simulation engine:
- **Daily Admissions:** Daily cadence (1D) forecasting on the Hero DMC benchmark with interactive 1–30d horizon selection (+7d, +14d, +30d), connecting historical observations at forecast origin ($T_0$) to model point predictions.
- **Weekly ICU Capacity:** Weekly cadence (1W) facility capacity projections on NHSN HRD with 1–8w horizon toggles (+1w, +2w, +4w, +8w) in physical bed units.
- **Strict Confidence Intervals:** Uncertainty bands are displayed only when the model genuinely generates valid prediction bounds (e.g. Monte Carlo Dropout LSTM).
- **Occupancy Rate Guardrail:** Surfaces clear operational disclaimers and guidance when derived metrics cannot be mathematically grounded without concurrent population-matched capacity.
- **Scenario Overlay:** Visualizes simulated surge projections (+15%, +30%) from the deterministic simulation engine alongside baseline models without mutating operational data.
- **Model Provenance & Inspection:** Validation-based winner leaderboard (`val_mae`) with held-out test MAE isolation and clickable JSON run inspection modal.

---

## Scenario Comparison & Simulation UI (Chunk 3.2)

HospitalOps AI provides an interactive what-if scenario comparison workspace (`/simulations`) that allows operational managers to model operational stress scenarios, compare them against a baseline, and inspect capacity shortages:
- **Interactive Scenario Builder:** Supports three deterministic scenario archetypes:
  - `ADMISSION_SURGE`: Scale prospective admission volume by $\pm X\%$ (with quick presets like +15%, +30%) over a 1–30 day horizon.
  - `BED_CAPACITY_CHANGE`: Model hypothetical additions or subtractions of operational physical beds ($\pm 50$ beds, e.g. +10, +25, -10 beds) while strictly isolating hypothetical capacity adjustments from live bed inventory.
  - `RESOURCE_BOTTLENECK`: Stress-test resource demand ratios (ventilators, infusion pumps, dialysis machines) per occupied bed against verified current inventory counts.
- **Multi-Scenario Comparison Matrix:** Orchestrates multiple scenarios against a common baseline, displaying side-by-side peak occupancy %, peak bed deficits, shortage duration, cumulative unmet admissions, and bottleneck resources.
- **Coordinate-Mapped SVG Trajectory Chart:** Visualizes baseline curves, up to 4 scenario trajectories, effective bed capacity thresholds ($C$), and shaded deficit zones with interactive hover tooltips and series toggles.
- **Shortage Interval Breakdown:** Provides contiguous period breakdowns (start day, end day, duration, peak deficit, and affected resource) and deterministic operational takeaways.
- **Run History & JSON Inspection:** Slide-over run history drawer with timestamped runs and raw JSON inspection modals directly from backend response contracts.
- **Forecast Dashboard Integration:** Seamless navigation between forecasting (`/forecasts`) and scenario modeling (`/simulations`) with verified parameter reuse.

---

## Resource Optimization Engine (Chunk 3.3)

HospitalOps AI provides a mathematically grounded Mixed-Integer Linear Programming (MILP) planning engine that optimizes hospital bed capacities and movable critical equipment distributions against projected demand over a multi-period horizon:
- **Mathematical MILP Formulation:**
  - **Decision Variables:** Department surge bed activations ($x_{d,t}^{\text{surge}} \in \mathbb{Z}_{\ge 0}$), unmet bed shortages ($s_{d,t}^{\text{bed}} \ge 0$), movable equipment allocations ($y_{r,d,t} \in \mathbb{Z}_{\ge 0}$), equipment deficits ($s_{r,d,t}^{\text{equip}} \ge 0$), and equipment transfer churn linearization ($z_{r,d,t}^{\Delta} \ge 0$).
  - **Multi-Objective Balancing:** Minimizes patient bed shortages, unfulfilled equipment requirements, surge bed operational costs, and inter-departmental transfer churn with clinical priority weights ($w^{\text{shortage}}=100, w^{\text{equip}}=50, w^{\text{surge}}=5, w^{\text{transfer}}=1$).
  - **Hard Operational Constraints:** Enforces surge bed pool conservation ($\sum_d x_{d,t}^{\text{surge}} \le B^{\text{surge}}$), equipment inventory conservation ($\sum_d y_{r,d,t} \le Q_r^{\text{avail}}$), and linearized demand balance across every horizon period.
- **High-Performance Exact Solver:**
  - Integrated with **HiGHS** via `scipy.optimize.milp` without external C-binary bloat. Solves multi-department 30-day horizons in $<50$ milliseconds with guaranteed integrality ($\le 10^{-5}$) and optimality gap tracking.
- **Independent Solution Validator:**
  - Automatically verifies solution feasibility, checks bounds, audits non-negativity and integer tolerances, detects active binding bottlenecks (e.g. exhausted surge beds or critical equipment inventory), and diagnoses infeasibilities.
- **Counterfactual Baseline Comparison:**
  - Evaluates an unoptimized status quo baseline ($x^{\text{surge}}=0$, static inventory) against identical demand to quantify exact percentage reduction in shortages and net patient-days saved.
- **Auditable REST API & RBAC:**
  - `POST /api/v1/optimization/solve`: Run MILP optimization across departments, movable equipment, and horizons.
  - `GET /api/v1/optimization/baseline`: Retrieve current operational baseline data (beds, inventory, 7-day forecast demand).
  - `GET /api/v1/optimization/runs`: Paginated historical optimization runs.
  - `GET /api/v1/optimization/runs/{run_id}`: Detailed plan inspection, objective breakdown, and recommendations.
  - Secured via `optimization.run` and `optimization.read` permissions.
- **Strict Operational Safety Boundary:**
  - Produces advisory allocation recommendations for human review. Never mutates live operational bed, patient, admission, or equipment records.

---

## Recommendation Explanation & Plan Review (Chunk 3.4)

HospitalOps AI provides an evidence-based recommendation explanation engine and human-in-the-loop review workspace (`/optimizations`):
- **Deterministic Explanation Layer:**
  - Dedicated `OptimizationExplanationGenerator` (`backend/app/optimization/explanation.py`) translates solver matrices and validation outputs into transparent, auditable natural-language explanations without relying on remote or hallucinatory LLMs.
- **Objective Function Deconstruction:**
  - Directly explains the four-part multi-criteria penalty function: Unmet Bed Demand Penalty, Surge Bed Activation Overhead, Equipment Deficit Penalty, and Equipment Transfer Friction, displaying physical units, weights, score values, and percentage contributions.
- **Department & Equipment Allocation Rationales:**
  - Provides department-specific capacity explanations (baseline capacity, peak demand, surge beds allocated, effective capacity, unmet demand, and assigned movable equipment).
  - Analyzes equipment inventory conservation (`BINDING` when pool is fully exhausted, `SLACK` when reserves remain).
- **Binding Constraint & Bottleneck Diagnostics:**
  - Audits surge bed pool limits, individual ward ceilings, and equipment inventory conservation with exact limits, actual values, and slack calculations ($L - A$).
- **Counterfactual Baseline Comparison:**
  - Side-by-side evaluation against status quo baseline on identical demand trajectories, calculating net patient-days of shortage averted and percentage reductions with robust zero-handling.
- **Optimization Plan Review Workspace:**
  - Production React workspace (`frontend/src/pages/Operations/OptimizationReview.tsx`) with solver status badges, executive rationale banner, KPI summary cards, interactive review views, historical plan browser, and raw JSON inspection modal.
- **Exposed REST API & Security:**
  - `GET /api/v1/optimization/runs/{run_id}/explanation`: Retrieve structured explanation package.
  - Secured via `optimization.read` permission (ADMIN, OPERATIONS_MANAGER, DOCTOR).
  - All recommendations are strictly advisory decision-support and explicitly labeled as hypothetical proposals awaiting human sign-off.

---

## Unified Decision Intelligence Workspace (Chunk 3.5)

HospitalOps AI unifies prospective simulation, scenario modeling, and constrained optimization into a cohesive decision intelligence cockpit (`/decision`):
- **Unified 5-Stage Decision Workflow:**
  - Connects Operational Baseline Context ➔ Scenario Simulation ➔ HiGHS Optimization ➔ 3-Way Cross-Workflow Comparison ➔ Recommendation Review.
- **Simulation-to-Optimization Parameter Derivation:**
  - Automated adapter (`prepare_optimization_from_simulation`) translates simulated admission surges, bed conversions, or equipment bottlenecks into verified optimization parameters without data fabrication or manual re-entry.
- **3-Way Cross-Workflow Comparison Matrix:**
  - Directly compares Baseline (Status Quo), Unmitigated Simulation, and Optimized Allocation Plan on identical horizons and units.
  - Computes net shortage days averted, peak bed deficit reductions (with division-by-zero protection), equipment deficit fulfillment, and surge bed buffer efficiency.
- **Decision Provenance & Traceability:**
  - Stores `origin_simulation_id` and `origin_scenario_name` in optimization provenance matrices, linking hypothetical simulations directly to their solved plans.
- **Cross-Page Deep Linking:**
  - "Optimize in Decision Workspace →" buttons in Scenario Comparison (`/simulations`) and origin simulation badges in Optimization Review (`/optimizations`).
- **REST Endpoints & Security:**
  - `GET /api/v1/optimization/prepare-from-simulation/{simulation_id}` (requires `optimization.run`).
  - `GET /api/v1/optimization/compare-decision/{simulation_id}/{run_id}` (requires `optimization.read`).
  - Strict read-only operational safety: strictly advisory decision support without automated mutations of beds, equipment, or patient records.

---

## Hospital Knowledge & RAG Ingestion Pipeline (Chunk 4.1)

HospitalOps AI establishes a production-quality, modular document ingestion pipeline that transforms approved hospital documentation into structured, versioned, embedded, and indexed knowledge for Retrieval-Augmented Generation (RAG):
- **10-Stage Pipeline Lifecycle:**
  - Sequentially executes `DOCUMENT_INPUT` ➔ `FILE_VALIDATION` ➔ `DOCUMENT_EXTRACTION` ➔ `CONTENT_CLEANING` ➔ `METADATA_EXTRACTION` ➔ `DOCUMENT_CHUNKING` ➔ `PRIVACY_VALIDATION` ➔ `EMBEDDING_GENERATION` ➔ `VECTOR_INDEXING` ➔ `COMPLETED` with sub-millisecond stage telemetry tracking.
- **Multi-Format Document Parsing:**
  - High-fidelity extraction supporting PDF (`pypdf`), DOCX (`python-docx`), Markdown, Plain Text, and HTML (`BeautifulSoup4`).
  - Automatically converts Word and HTML tables into markdown tables (`| Col1 | Col2 |`) to retain relational context across chunk boundaries.
  - Detects scanned PDFs without extractable text layers to flag `requires_ocr`.
- **Healthcare Privacy & PHI Quarantine Boundary:**
  - Automatically scans extracted text for Protected Health Information (PHI) and clinical dataset keys (MRNs, SSNs, phone numbers, MIMIC-IV `hadm_id`, `subject_id`, `stay_id`).
  - Documents violating healthcare privacy boundaries are quarantined and blocked from vector indexing.
- **Structure-Aware Chunking & Vector Persistence:**
  - Breaks text along structural boundaries (headings `#`, `##`, `###`, paragraphs, atomic tables) with configurable target token counts (default: 512) and sliding overlap (default: 64).
  - Emits deterministic chunk identifiers (`{doc_id}_v{version}_c{idx}`) with section headings, token counts, and page markers.
  - Persistent on-disk vector storage via **ChromaDB** (`hospitalops_knowledge` collection) with exact metadata filtering by document, version, category, and access level.
- **Deterministic Offline Embedding Architecture:**
  - Modular `EmbeddingProvider` protocol with default `LocalDeterministicEmbedder` (fast, 100% offline, 384-dimensional L2-normalized dense vector generation) and optional `SentenceTransformerEmbedder` (`all-MiniLM-L6-v2`).
- **Deduplication & Atomic Document Versioning:**
  - SHA-256 content hashing detects exact duplicates (`is_duplicate = True`).
  - Re-uploading an existing document creates and increments versions ($v1 \to v2 \dots$) with atomic activation and rollback safety.
- **Hospital Knowledge Base UI (`/knowledge`):**
  - Dedicated React management cockpit (`frontend/src/pages/Knowledge/KnowledgeBase.tsx`) with catalog search/filtering, KPI metric cards, document upload modal (drag-and-drop), chunk inspector drawer, and 10-stage pipeline telemetry drawer.
- **REST Endpoints & RBAC:**
  - `POST /api/v1/knowledge/documents/upload` (requires `knowledge.manage`).
  - `GET /api/v1/knowledge/documents` (requires `knowledge.read`).
  - `GET /api/v1/knowledge/documents/{id}/chunks` (requires `knowledge.read`).
  - `POST /api/v1/knowledge/documents/{id}/reindex` (requires `knowledge.manage`).
  - `DELETE /api/v1/knowledge/documents/{id}` (requires `knowledge.manage`).
  - `GET /api/v1/knowledge/stats` and `/categories` (requires `knowledge.read`).

---

## Semantic Vector Search & Knowledge Retrieval Engine (Chunk 4.2)

HospitalOps AI provides a secure, reusable semantic retrieval system over indexed hospital knowledge documents:
- **Embedding Space Compatibility Verification:**
  - Formulates `embedding_space_id = f"{provider}:{model}:d{dimension}:{metric}"` stored in collection metadata.
  - `KnowledgeRetriever` verifies space identity before search and prevents cross-model vector queries by raising `EmbeddingSpaceMismatchError` (HTTP 409).
- **Server-Side RBAC Access Enforcement:**
  - `SearchFilterBuilder` derives authorized access tiers directly from user JWT claims (`Role.ADMIN` sees all levels; `Role.OPERATIONS_MANAGER` sees up to `RESTRICTED`; `Role.DOCTOR` sees `PUBLIC` and `INTERNAL`).
  - Client-side tampering or unauthorized elevation attempts are rejected server-side.
- **Repository Post-Validation:**
  - Automatically verifies all vector search candidates against the persistent MongoDB document repository.
  - Drops chunks belonging to quarantined documents, inactive documents, or superseded versions unless explicitly requested.
- **Provenance & Relevance Ranking:**
  - `ResultRanker` maps raw Chroma cosine distance $d \in [0, 2]$ to normalized similarity score $s = \max(0.0, \min(1.0, 1.0 - d))$.
  - Implements document-level diversity capping (`max_chunks_per_doc = 3`), min-score threshold filtering, and sentence-bounded excerpt extraction.
  - Provides full provenance: rank position, similarity percentage, cosine distance, document title, version, section heading, and page marker.
- **Evaluated Retrieval Quality Benchmark:**
  - Tested across operational policies (ED Surge, Ventilator SOP, Infection Prevention Guidelines): **MRR = 1.0**, **Precision@1 = 1.0**, **Recall@3 = 1.0**.
- **Interactive Semantic Search Workbench (`/knowledge`):**
  - Dedicated "Semantic Search Engine" tab in `KnowledgeBase.tsx` with natural-language query input, sample prompt shortcuts, Top-K and min-score controls, latency/vector-space telemetry pills, and expandable chunk cards with links to the Chunk Inspector and Document Detail drawers.
- **REST Endpoints & Security:**
  - `POST /api/v1/knowledge/search` (requires `knowledge.read`).
  - `GET /api/v1/knowledge/search/health` (requires `knowledge.read`).
  - Non-clinical safety invariant: strictly decision support, no LLM answer generation in Chunk 4.2. Queries are never logged in plaintext to protect operational inquiry privacy.

---

## Retrieval API — RAG Context Retrieval & Assembly Layer (Chunk 4.3)

HospitalOps AI provides a token-budget-aware RAG context assembly layer that bridges semantic vector retrieval with downstream decision intelligence:
- **Strict Token Budgeting & Capacity Control:**
  - Dedicated `TokenBudgetManager` (`backend/app/knowledge/retrieval/token_budget.py`) enforces strict context token ceilings (`max_context_tokens`, 200–16,000 tokens).
  - Greedily packs candidate chunks according to relevance ranking while accounting for citation headers and formatting overhead.
  - Automatically records an audit trail of omitted chunks (`SkippedChunkInfo`) with exact reasons (`token_budget_exceeded`).
- **Offline Deterministic Token Accounting:**
  - Utilizes `tiktoken` with `cl100k_base` vocabulary offline without external network dependencies.
  - Gracefully falls back to conservative word-to-token ratios (~1.33 tokens/word) in restricted environments.
- **Prompt Injection Defense & Boundary Isolation:**
  - `ContextBuilder` wraps all retrieved passages within `<reference_content>` boundary tags, neutralizing injection attempts (`</reference_content>` $\to$ `&lt;/reference_content&gt;`).
  - Prepends an authoritative operational boundary header that explicitly declares retrieved content as reference data, preventing prompt escaping.
- **Traceable Source Citation Mapping:**
  - `CitationBuilder` emits stable, sequential bracketed markers (`[S1]`, `[S2]`) with human-readable references containing document title, active version, section heading, and page number.
- **Flexible Ordering Strategies:**
  - `RELEVANCE`: Highest semantic similarity first (optimal for direct Q&A).
  - `DOCUMENT_ORDER`: Grouped by document and ordered sequentially by `chunk_index` (optimal for procedural continuity).
  - `GROUPED_BY_DOC`: Grouped by document with highest similarity group first (optimal for multi-document synthesis).
- **Explicit Sufficiency Classification:**
  - `RetrievalContextOrchestrator` expands candidate pool ($k_{\text{cand}} = \max(\text{top\_k} \times 3, 15)$) and evaluates relevance against calibrated thresholds ($s \ge 0.10$).
  - Emits explicit status contracts: `SUCCESS`, `PARTIAL_CONTEXT`, `INSUFFICIENT_CONTEXT`, `NO_RESULTS`, `FAILED`.
- **Interactive Context Assembler Workbench (`/knowledge`):**
  - Dedicated "RAG Context Assembler" tab in `KnowledgeBase.tsx` featuring a real-time token budget utilization meter (content vs. overhead breakdown), candidate vs. selected telemetry, view switchers (Context Blocks, Source Citations table, Prompt-Safe Formatted Context with one-click copy, and Excluded Chunks audit table), and parameter controls (Top-K, Token Budget 500–8000, Ordering, Min Score).
- **REST Endpoints & RBAC:**
  - `POST /api/v1/knowledge/retrieve` (requires `knowledge.read`).
  - Strict inquiry privacy: user query strings are never logged in plaintext server logs.
  - Non-clinical decision-support boundary: strictly context assembly; LLM answer generation and autonomous agents are scoped for Milestone 4, Chunk 4.4.

---

## Environment Configuration

Copy `.env.example` to `.env` and configure:

| Variable | Description | Required |
|---|---|---|
| `APP_ENV` | Runtime environment (`development` / `staging` / `production`) | Yes |
| `APP_NAME` | Application name | Yes |
| `MONGODB_URI` | MongoDB connection URI | Yes |
| `MONGODB_DATABASE` | Database name | Yes |
| `REDIS_URL` | Redis connection URL | Yes |
| `CORS_ORIGINS` | Allowed CORS origins (comma-separated) | No |
| `LOG_LEVEL` | Logging level | No |
| `BACKEND_PORT` | Backend port override (default: 8000) | No |
| `FRONTEND_PORT` | Frontend port override (default: 5173) | No |
| `MLFLOW_TRACKING_ENABLED` | Enable MLflow tracking in pipeline runs (default: `False`) | No |
| `MLFLOW_TRACKING_URI` | MLflow tracking store URI (default: `sqlite:///backend/ml/mlflow.db`) | No |
| `MLFLOW_EXPERIMENT_NAME` | MLflow experiment group name (default: `hospitalops-forecasting`) | No |

See `.env.example` for the full list including future-chunk placeholders.

**Never commit `.env` files or real credentials.**

---

## Architecture

See [`docs/architecture/overview.md`](docs/architecture/overview.md) for the full architecture documentation.

See [`docs/decisions/`](docs/decisions/) for Architecture Decision Records (ADR-001 to ADR-016).

---

## Contributing

1. Read [`AGENTS.md`](AGENTS.md) — the engineering constitution.
2. Follow the engineering rules therein.
3. Write tests for new backend features.
4. Document architectural decisions as ADRs.
5. Use focused commits per chunk.
