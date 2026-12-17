# HospitalOps AI — Engineering Constitution

## Project Identity

**Project:** HospitalOps AI
**Purpose:** Agentic AI-powered hospital operations intelligence and resource optimization platform.

HospitalOps AI is an **operational decision-support system** that combines hospital operational
data, real-time occupancy information, machine-learning forecasting, resource optimization,
retrieval-augmented generation, and multi-agent orchestration to help hospital administrators
make better operational decisions.

---

## Architecture Principles

The system is built on a strict separation of responsibilities:

```
LLM / Agents
    → reasoning and orchestration only
    → never used for deterministic calculations
    → never allowed to silently invent database facts

Python Services
    → deterministic business logic
    → calculations, transformations, validations

ML Models
    → prediction and forecasting
    → inference only, never decision authority

Optimization Engine
    → resource allocation algorithms
    → deterministic, explainable outputs

RAG
    → hospital knowledge retrieval
    → grounded in real documents

MongoDB
    → system of record
    → authoritative persistence layer

Redis
    → cache, transient state, and event infrastructure
    → not a system of record
```

**Key invariants:**
- Never use an LLM for calculations that should be deterministic.
- Never allow an LLM to silently invent database facts.
- Never mix clinical diagnosis functionality into this project.
- All consequential operational recommendations must support human review before action.

---

## Healthcare Safety Boundary

HospitalOps AI is an **operational decision-support platform**, not a clinical decision-making
system. This distinction is non-negotiable and must be enforced at every layer.

### The system MAY:
- Analyze hospital operations
- Predict bed demand and occupancy
- Predict ICU and ward utilization
- Identify operational risks
- Simulate what-if scenarios
- Recommend resource allocations
- Retrieve operational policies via RAG
- Summarize operational data
- Generate operational alerts
- Assist hospital administrators

### The system MUST NOT:
- Diagnose patients
- Prescribe medications or treatments
- Determine medical treatment plans
- Independently discharge patients
- Replace or override clinicians
- Autonomously make clinical decisions
- Present operational recommendations as clinical authority

Any feature that risks crossing this boundary must be reviewed and explicitly rejected or scoped.

---

## Engineering Rules

### Code Quality
- Prefer clear, maintainable code over clever code.
- Keep modules small and focused on a single responsibility.
- Use strong typing wherever practical (TypeScript on frontend, Pydantic on backend).
- Avoid duplicated business logic.
- Separate API, service, repository, and model concerns.
- Do not introduce unnecessary abstractions.
- Do not rewrite working code without a strong documented reason.
- Preserve backwards compatibility unless a breaking change is explicitly justified.

### Configuration
- Never hardcode credentials anywhere in the codebase.
- Never commit secrets or API keys.
- Use environment variables for all environment-specific configuration.
- Maintain `.env.example` with all required keys and safe placeholder values.
- Validate required configuration at application startup; fail fast with a clear error.

### APIs
- Use RESTful naming conventions.
- Version all APIs under `/api/v1/` from the start.
- Use Pydantic schemas for request and response validation.
- Return consistent error response structures.
- Keep API contracts documented.
- Do not expose internal implementation details in API responses.

### Testing
Every meaningful backend feature must have tests. Prefer:
```
unit tests       → isolated logic, no external dependencies
integration tests → service interaction with real or mock databases
API tests        → endpoint behavior via HTTP client
```
Tests must pass before a chunk is considered complete.

### Logging
- Use structured logging.
- Log at appropriate levels (DEBUG, INFO, WARNING, ERROR, CRITICAL).
- Never log credentials, tokens, or patient data.
- Include correlation IDs for request tracing where practical.

### Error Handling
- Handle errors at the appropriate layer.
- Return user-friendly error messages from APIs.
- Log full error details server-side.
- Never expose stack traces to API consumers.

### Git
- Each completed chunk should produce a focused, atomic commit.
- Do not make unrelated changes in the same commit.
- Write meaningful commit messages describing what changed and why.

### Auditability
- Every consequential action should be traceable.
- Design for audit logs from the beginning, even if not fully implemented yet.
- Agent decisions must be explainable and logged.

### Dependency Discipline
- Do not install packages merely because they may be useful later.
- Every dependency must serve a current, justified purpose.
- Review dependencies for security and maintenance status.
- Prefer well-maintained, widely-used libraries.

---

## Architectural Decision Records

All significant architectural decisions must be documented in `docs/decisions/`.

Format: `ADR-NNN-short-title.md`

See `docs/decisions/ADR-001-layered-architecture.md` for the founding architectural decision.

---

## Technology Stack

| Layer          | Technology                        |
|----------------|-----------------------------------|
| Frontend       | React, TypeScript, Vite, Tailwind |
| Backend        | Python, FastAPI, Pydantic, Uvicorn|
| Database       | MongoDB (Atlas in production)     |
| Cache / Events | Redis                             |
| ML (future)    | To be determined per chunk        |
| Agents (future)| To be determined per chunk        |
| RAG (future)   | To be determined per chunk        |
| Infrastructure | Docker, Docker Compose            |

---

## Authoritative Persistent Rules & Roadmap

For full persistent rules, operational guidelines, and live task tracking across agent sessions, see:
[`docs/antigravity/PROJECT-CONTEXT.md`](docs/antigravity/PROJECT-CONTEXT.md).

### Persistent Workflow Rules Summary:
1. **Synchronize Instructions & Roadmap:** Update `PROJECT-CONTEXT.md`, `README.md`, and technical documentation after every chunk.
2. **Every Completed Task Must Be GitHub Push-Ready:** Run tests, lint, and build. Create a clean, focused local git commit with conventional naming. **Never run `git push` unless the user explicitly authorizes it.**
3. **Use Antigravity Capabilities Appropriately:** Keep one primary orchestrator for integration and safety while using focused subagents for verification.

---

## Implementation Status

| Chunk | Description | Status |
|:---|:---|:---|
| 1.1 | MongoDB Data Model & Persistence Layer | ✅ Complete |
| 1.2 | Authentication + RBAC | ✅ Complete |
| 1.3 | Patient + Admission APIs | ✅ Complete |
| 1.4 | Bed + Resource Management | ✅ Complete |
| 1.5 | Historical Dataset Ingestion (Hero DMC, NHSN & MIMIC-IV) | ✅ Complete |
| 1.6 | Hospital Operations Dashboard | ✅ Complete |
| 2.1 | Data / ML Pipeline Foundation | ✅ Complete |
| 2.2 | Baseline Forecasting Models | ✅ Complete |
| 2.3 | ARIMA + Prophet Statistical Forecasting | ✅ Complete |
| 2.4 | Deep Learning Forecasting with LSTM | ✅ Complete |
| 2.5 | Model Evaluation & Selection Engine | ✅ Complete |
| 2.6 | MLflow Integration | ✅ Complete |
| 2.7 | Forecasting API | ✅ Complete |
| 2.8 | Forecast Dashboard | ✅ Complete |
| 3.1 | What-if Simulation Engine | ✅ Complete |
| 3.2 | Scenario Comparison & Simulation UI | ✅ Complete |
| 3.3 | Resource Optimization Engine (MIP) | ✅ Complete |
| 3.4 | Recommendation Explanation & Plan Review | ✅ Complete |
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
| 5.6.6 | Multi-Agent Transparency Workspace | ✅ Complete |
| 5.6.7 | Multi-Agent End-to-End Verification & Final Acceptance | ✅ Complete |
| 6.1 | Event-Driven Architecture & Event System | ✅ Complete |
| 6.1.1 | Event System Hardening Audit & Reliability Verification | ✅ Complete |
| 6.2 | Real-Time Event Processing & Operational Rule Engine | ✅ Complete |
| 6.3 | Monitoring agent → investigation pipeline (forecast, simulate, optimize) | ✅ Complete |
| 6.4 | Human approval (approve / reject / modify) with audit log | ✅ Complete |
| 6.5 | Alerts (in-app + optional webhook), Approvals page, alert indicator, WebSocket live feed (`/api/v1/live/ws`, 60 s poll fallback) | ✅ Complete |
| — | Real LLM providers (Groq, Ollama) with fallback; mock stays default | ✅ Complete |
| — | Synthetic SOP knowledge seed + offline retrieval fix | ✅ Complete |
| 6.6 | Background worker: simulation and optimizer jobs on Redis, job records in MongoDB, live `job.finished` events | ✅ Complete |
| 7 | AI Command Center: situation report, reasons, why/what-if shortcuts, approve or reject from the dashboard; copilot finds similar past surges | ✅ Complete |
| 8.4 | Production Docker images (non-root backend, nginx frontend with /api proxy) | ✅ Complete |
| 8.5 | CI: Google Cloud Build config + local check script (GitHub Actions not used) | ✅ Written |
| 8.6 | GCP Cloud Run deployment in Terraform | ✅ Written, not yet applied |

---

## Contributing

1. Read this file and [`docs/antigravity/PROJECT-CONTEXT.md`](docs/antigravity/PROJECT-CONTEXT.md) before making changes.
2. Follow the engineering and healthcare safety rules.
3. Run tests, linter, and builds before completing any task.
4. Document architectural decisions in `docs/decisions/`.
5. Create a clean local git commit for completed tasks (do not auto-push).