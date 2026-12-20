# Earnings Call & Q&A Signal Engine

Production-grade earnings-call surveillance workbench engineered for institutional asset management and FDE workflows. Eliminates numerical hallucinations via deterministic Python GAAP-to-Non-GAAP reconciliation, enforces multi-tenant RBAC deal-room isolation, captures Human-in-the-Loop (HITL) analyst feedback traces, and gates deployments behind an automated 12-case eval harness.

## Key Engineering Features

- **Zero LLM Arithmetic:** All GAAP Operating Income -> Non-GAAP Adjusted EBITDA bridges and QoQ deltas are computed deterministically in Python (`backend/app/engine/signal_engine.py`) with verifiable expressions exposed in the UI.
- **12-Case Numerical Hallucination Eval Harness (`backend/evals/run_evals.py`):** Automated CI gate verifying fiscal quarter alignment, `$M` vs. `$B` unit integrity, exact GAAP/Non-GAAP bridge reconciliation, citation checksums, and RBAC redaction.
- **Human-in-the-Loop (HITL) Expert Feedback Queue:** Analysts approve or override scored transcript signals (`POST /api/hitl/feedback`), persisting golden regression traces to SQLite.
- **RBAC Deal-Room Guard & Zero-Data-Retention Policy:** Enforces `X-RBAC-Role` separation (`public` vs. `restricted` deal-room access) and emits `X-Data-Retention: zero` headers on all responses.
- **Kubernetes / Helm Blueprint (`deploy/`):** Includes non-root `deploy/Dockerfile` and `deploy/helm/` (`Chart.yaml`, `values.yaml`, `templates/deployment.yaml`) ready for enterprise multi-tenant deployment.

## Quick Start

```bash
uv venv .venv
source .venv/bin/activate
uv pip install -r requirements.txt
cp .env.example .env
python backend/scripts/generate_snapshots.py
python backend/evals/run_evals.py
pytest -q
uvicorn app.main:app --app-dir backend --reload --port 8000
```
