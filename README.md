<div align="center">

# AdWise

### From campaign CSVs to forecasts, budget scenarios, and executive-ready marketing insights.

**An AI-powered marketing intelligence platform combining deterministic analytics, chronological ML forecasting, constrained budget optimization, and a grounded multi-agent assistant.**

[Live Demo](https://adwise-ai-powered-customer-acquisit.vercel.app/)

</div>

---

## What it does

Upload marketing campaign data and AdWise turns it into a decision workflow:

**Upload CSV → Validate & Normalize → Analyze Performance → Forecast Outcomes → Optimize Budget → Generate AI Strategy**

Instead of asking an LLM to invent business numbers, AdWise calculates metrics and model outputs in Python first. The AI workflow uses those verified results to explain performance and help explore scenarios.

## Explore the platform

| Capability | What you get |
|---|---|
| **Campaign analytics** | CAC, ROAS, CTR, CPC, CPL, conversion rate, revenue per customer, and contribution estimates |
| **Flexible CSV ingestion** | Column mapping, schema checks, date/value validation, duplicate checks, and channel normalization |
| **ML forecasting** | Chronological train/test evaluation comparing Ridge with Random Forest, Gradient Boosting, and XGBoost |
| **Budget optimization** | SciPy constrained allocation across channels with total-budget and channel-bound constraints |
| **Multi-agent strategy** | Six LangGraph specialists analyze data, performance, acquisition, forecasts, optimization, and strategy |
| **AI assistant** | Tool-based access to verified analytics, forecasts, and budget simulations |
| **Executive reporting** | Saved reports plus PDF and CSV exports |
| **Workspace security** | JWT authentication and workspace-level data isolation |

## The core design

<div align="center">

**Numbers come from deterministic code. AI interprets and coordinates.**

</div>

| Component | Role |
|---|---|
| Next.js dashboard | Campaign, channel, forecast, optimizer, and AI chat views |
| FastAPI backend | Auth, workspace boundaries, ingestion, analytics, ML, and agent APIs |
| Python analytics | Reproducible marketing metrics with safe denominator handling |
| ML service | Chronological evaluation, model comparison, persisted forecasting artifacts |
| SciPy optimizer | Budget allocation under explicit constraints |
| LangGraph + LiteLLM | Six-agent workflow and provider abstraction |
| PostgreSQL + Redis | Persistent workspace data and rate-limiting support |

## Workflow

1. Register and create a workspace.
2. Load demo data or upload a campaign CSV.
3. Review validation and normalized campaign data.
4. Explore channel and campaign performance.
5. Run forecasts and compare model results.
6. Set budget constraints and simulate allocation.
7. Ask the AI assistant to explain results or generate an executive strategy.
8. Export a report for further review.

## Quick start

### Docker Compose
1. Copy <code>.env.example</code> to <code>.env</code> and set a strong <code>SECRET_KEY</code>. An LLM provider key is optional.
2. Start the application:

```bash
docker compose up --build
```

3. Open **http://localhost:3000**, register, create a workspace, and choose **Load Demo Data** or **Upload CSV**.

### Local development

**Backend**
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

**Frontend**
```bash
cd frontend
npm install
npm run dev
```

**Tests**
```bash
cd backend
pytest -v
```

## Stack

**Frontend:** Next.js 14 · TypeScript · Tailwind CSS · Recharts · React Hook Form · Zod  
**Backend:** Python · FastAPI · Pydantic · SQLAlchemy · Alembic  
**Data & ML:** Pandas · NumPy · Scikit-learn · XGBoost · Joblib · SciPy  
**Agentic AI:** LangGraph · LiteLLM  
**Infra & quality:** PostgreSQL · Redis · Docker · Pytest · GitHub Actions

<details>
<summary><strong>ML and optimization details</strong></summary>

- Forecasting uses a chronological train/test split rather than assuming randomly shuffled observations represent future performance.
- Candidate models include Ridge, Random Forest, Gradient Boosting, and XGBoost.
- Evaluation reports MAE, RMSE, and MAPE when mathematically appropriate.
- Small datasets trigger a clearly labelled baseline fallback rather than pretending a robust model was trained.
- Budget optimization uses channel-specific concave diminishing-return curves and SciPy SLSQP subject to channel bounds and a total-budget constraint.

</details>

<details>
<summary><strong>Agent workflow & trust boundary</strong></summary>

Six specialist roles cover data analysis, campaign performance, customer acquisition intelligence, forecasting, budget optimization, and marketing strategy.

The workflow is grounded in verified Python outputs. Tool calls access analytics and scenario functions; generated language does not replace the underlying calculations. If no LLM key is configured, the app uses a transparent deterministic fallback for insights and chat.

</details>

<details>
<summary><strong>Known limitations</strong></summary>

- Attribution depends on campaign/channel revenue columns in the uploaded data; this is not multi-touch attribution.
- Budget response curves assume stationary channel elasticity over the modeled horizon.
- Historical validation does not guarantee future campaign performance.
- Predictions and budget scenarios are decision support, not causal proof that a spend change will create the predicted revenue.

</details>

---

**AdWise connects analytics, forecasting, optimization, and AI strategy in one workflow—while keeping business calculations verifiable.**
