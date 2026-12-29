<div align="center">

# AdWise

### From campaign CSVs to forecasts, budget scenarios, and executive-ready marketing insights.

</div>

## The project in brief

AdWise turns raw marketing campaign data into a decision workflow: upload a CSV, validate and normalize it, analyze performance, forecast outcomes, optimize budget allocation, and generate an AI-assisted strategy.

The key design principle is simple: **Python calculates the business numbers; AI interprets verified results and helps explore scenarios.**

---

## Full technical documentation

Deployed : https://adwise-ai-powered-customer-acquisit.vercel.app/

AdWise is a production-oriented marketing intelligence platform that transforms raw campaign CSV exports into deterministic analytics, chronological ML forecasts, constrained budget allocations, and multi-agent executive recommendations.

## Architecture

```
+-------------------------------------------------------------------------+
|                        Next.js 14 + TypeScript UI                       |
|  Overview · Campaigns · Channels · Forecasting · Optimizer · AI Chat    |
+------------------------------------+------------------------------------+
                                     | REST / JWT (Bearer)
+------------------------------------v------------------------------------+
|                             FastAPI Backend                             |
|  Auth · Workspaces · CSV Pipeline · Analytics · ML · Optimizer · Agents |
+--------+--------------------+--------------------+----------------------+
         |                    |                    |
+--------v--------+  +--------v--------+  +--------v--------+
|   PostgreSQL    |  |      Redis      |  |  LiteLLM +      |
|  (SQLAlchemy)   |  | (Rate Limiting) |  |  LangGraph      |
+-----------------+  +-----------------+  +-----------------+
```

## Technology Stack

- **Frontend:** Next.js 14 (App Router), TypeScript, Tailwind CSS, Recharts, React Hook Form, Zod, Lucide Icons
- **Backend:** Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, Pandas, NumPy, SciPy
- **Machine Learning:** Scikit-learn (Ridge, Random Forest, Gradient Boosting), XGBoost, Joblib, optional MLflow
- **Agentic AI:** LangGraph stateful multi-agent orchestration + LiteLLM provider abstraction (with deterministic fallback when no API key is configured)
- **Infrastructure:** Docker, Docker Compose, PostgreSQL 16, Redis 7, Pytest, GitHub Actions

## Features

1. **Multi-Workspace Auth & Isolation:** JWT authentication with bcrypt password hashing and strict workspace-level access checks.
2. **Flexible CSV Ingestion & Schema Mapping:** Auto-detects column mappings (`Date`, `Campaign`, `Channel`, `Spend`, `Revenue`, `Customers`, etc.), validates missing values, invalid dates, negative numbers, duplicates, and normalizes channel names (e.g., `fb ads` → `Meta Ads`).
3. **Deterministic Marketing Analytics:** Computes CAC, ROAS, CTR, CPC, CPL, Conversion Rate, Revenue per Customer, and Contribution Estimate safely with zero-denominator protection.
4. **ML Forecasting:** Chronological train/test split comparing Ridge baseline vs. Random Forest, Gradient Boosting, and XGBoost. Reports MAE, RMSE, and MAPE (when mathematically appropriate), persists models with Joblib, and falls back transparently to a labelled baseline if data is too small.
5. **Constrained Budget Optimizer:** Uses SciPy SLSQP over channel-specific concave diminishing-returns curves (`alpha * spend^beta`) under min/max channel bounds and total budget constraints.
6. **LangGraph Multi-Agent Workflow:** Orchestrates 6 specialized agents (Data Analyst, Campaign Performance, Customer Acquisition Intelligence, Forecasting, Budget Optimization, and Marketing Strategist) grounded strictly in verified Python outputs.
7. **AI Marketing Assistant:** Conversational interface with tool calling (`get_overall_performance`, `get_channel_performance`, `simulate_budget_allocation`, `get_revenue_forecast`, etc.).
8. **Executive Reports & Export:** Generates and stores executive reports with PDF (ReportLab) and formula-injection-safe CSV exports.

## Repository Structure

```
Adwise/
├── backend/
│   ├── alembic/                 # Database migration environment
│   ├── app/
│   │   ├── agents/              # LangGraph workflow, LiteLLM client, AI assistant
│   │   ├── api/v1/              # Versioned FastAPI routers
│   │   ├── core/                # Config, DB, security, rate limiter
│   │   ├── models/              # SQLAlchemy ORM models
│   │   ├── schemas/             # Pydantic request/response schemas
│   │   └── services/            # CSV pipeline, analytics, ML, optimizer, exporter
│   ├── tests/                   # Pytest unit & E2E integration tests
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── src/app/                 # Next.js App Router pages
│   ├── src/components/          # AppShell, AuthGate, CsvUploadModal, AppProvider
│   ├── src/lib/                 # Typed API client & formatters
│   ├── Dockerfile
│   └── package.json
├── .github/workflows/ci.yml
├── docker-compose.yml
└── .env.example
```

## Quick Start (Docker Compose)

1. Copy `.env.example` to `.env` and set a strong `SECRET_KEY` (and optionally an LLM key such as `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, or `GEMINI_API_KEY`).
2. Start the full stack:
   ```bash
   docker compose up --build
   ```
3. Open `http://localhost:3000` in your browser, register an account, create a workspace, and click **Load Demo Data** or **Upload CSV**.

## Local Development (Without Docker)

### Backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate | macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

## Running Tests

```bash
cd backend
pytest -v
```

## Environment Variables

| Variable | Description | Default |
|---|---|---|
| `DATABASE_URL` | SQLAlchemy DB URI (`postgresql+psycopg://...` or `sqlite:///...`) | `sqlite:///./storage/adwise.db` |
| `SECRET_KEY` | JWT signing secret | dev default (change in prod) |
| `REDIS_URL` | Redis URL for rate limiting | unset (in-memory fallback) |
| `LLM_MODEL` | LiteLLM model identifier | `gpt-4o-mini` |
| `OPENAI_API_KEY` / `GEMINI_API_KEY` / `ANTHROPIC_API_KEY` | Optional LLM provider key | unset (deterministic fallback) |
| `MLFLOW_ENABLED` | Enable MLflow experiment logging | `false` |
| `NEXT_PUBLIC_API_URL` | Backend API base URL for frontend | `http://localhost:8000/api/v1` |

## Deployment Notes (Render + Managed Postgres/Redis)

- Deploy `backend/` as a Web Service using `backend/Dockerfile` with `DATABASE_URL` pointing to Managed PostgreSQL and `REDIS_URL` pointing to Managed Redis.
- Deploy `frontend/` as a Web Service using `frontend/Dockerfile` with build-arg/env `NEXT_PUBLIC_API_URL` set to your backend URL.
- **Storage note:** Production PaaS filesystems are ephemeral; mount a persistent disk at `/app/storage` or swap `UPLOAD_STORAGE_DIR`/`MODEL_STORAGE_DIR` for S3/object storage in `datasets.py` and `forecasting.py`.

## Known Limitations

- Attribution relies on the channel/campaign revenue columns provided in the uploaded CSV (no multi-touch attribution modeling).
- Budget optimizer curves assume stationary channel elasticity over the modeled horizon.
- When no LLM API key is configured, AI insights and chat run in transparent deterministic-fallback mode using verified Python analytics rather than generative prose.
