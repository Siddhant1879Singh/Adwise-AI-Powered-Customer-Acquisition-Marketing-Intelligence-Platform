import json
import re
from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.agents.llm_client import call_llm_text, is_llm_available
from app.models.db_models import Forecast, ModelRun, UploadedDataset
from app.services.analytics_engine import (
    compare_date_ranges,
    compute_campaign_breakdown,
    compute_channel_breakdown,
    compute_overview,
    load_campaign_df,
)
from app.services.optimizer import optimize_budget


class MarketingDataTools:
    """Deterministic data tools exposed to the AI Marketing Assistant."""

    def __init__(self, db: Session, workspace_id: str, dataset_id: Optional[str], currency: str):
        self.db = db
        self.workspace_id = workspace_id
        self.dataset_id = dataset_id
        self.currency = currency
        self.df = load_campaign_df(db, workspace_id, dataset_id)

    def get_overall_performance(self) -> Dict[str, Any]:
        return compute_overview(self.df)["metrics"]

    def get_channel_performance(self) -> List[Dict[str, Any]]:
        return compute_channel_breakdown(self.df)

    def get_campaign_performance(self) -> List[Dict[str, Any]]:
        return compute_campaign_breakdown(self.df)

    def compare_date_ranges(self, days: int = 30) -> Dict[str, Any]:
        if self.df.empty:
            return {"error": "No data available."}
        max_dt = self.df["date"].max()
        b_start = max_dt - timedelta(days=days - 1)
        a_end = b_start - timedelta(days=1)
        a_start = a_end - timedelta(days=days - 1)
        return compare_date_ranges(self.df, a_start, a_end, b_start, max_dt)

    def get_customer_acquisition_forecast(self) -> Dict[str, Any]:
        fc = (
            self.db.query(Forecast)
            .filter(Forecast.workspace_id == self.workspace_id, Forecast.target == "customers_acquired")
            .order_by(Forecast.created_at.desc())
            .first()
        )
        if not fc:
            return {"available": False, "message": "No customer acquisition forecast has been trained yet."}
        mr = self.db.query(ModelRun).filter(ModelRun.id == fc.model_run_id).first()
        return {
            "available": True,
            "horizon_days": fc.horizon_days,
            "summary": fc.summary,
            "model_name": mr.model_name if mr else None,
            "metrics": mr.metrics if mr else None,
            "limitations": mr.limitations if mr else [],
        }

    def get_revenue_forecast(self) -> Dict[str, Any]:
        fc = (
            self.db.query(Forecast)
            .filter(Forecast.workspace_id == self.workspace_id, Forecast.target == "revenue")
            .order_by(Forecast.created_at.desc())
            .first()
        )
        if not fc:
            return {"available": False, "message": "No revenue forecast has been trained yet."}
        mr = self.db.query(ModelRun).filter(ModelRun.id == fc.model_run_id).first()
        return {
            "available": True,
            "horizon_days": fc.horizon_days,
            "summary": fc.summary,
            "model_name": mr.model_name if mr else None,
            "metrics": mr.metrics if mr else None,
            "limitations": mr.limitations if mr else [],
        }

    def simulate_budget_allocation(self, total_budget: float, objective: str = "revenue") -> Dict[str, Any]:
        return optimize_budget(self.df, total_budget=total_budget, objective=objective)

    def get_data_quality_report(self) -> Dict[str, Any]:
        ds = None
        if self.dataset_id:
            ds = self.db.query(UploadedDataset).filter(UploadedDataset.id == self.dataset_id).first()
        else:
            ds = (
                self.db.query(UploadedDataset)
                .filter(UploadedDataset.workspace_id == self.workspace_id, UploadedDataset.status == "processed")
                .order_by(UploadedDataset.created_at.desc())
                .first()
            )
        if not ds or not ds.validation_report:
            return {"available": False}
        return {"available": True, "dataset_name": ds.name, **ds.validation_report}


def _extract_budget_from_query(q: str) -> Optional[float]:
    lower = q.lower()
    # Handle "5 lakh" / "5l"
    m_lakh = re.search(r"(\d+(?:\.\d+)?)\s*(?:lakh|lac|lakhs)", lower)
    if m_lakh:
        return float(m_lakh.group(1)) * 100000.0
    m_k = re.search(r"[$₹€£]?\s*(\d+(?:,\d{3})*(?:\.\d+)?)\s*k\b", lower)
    if m_k:
        return float(m_k.group(1).replace(",", "")) * 1000.0
    m_m = re.search(r"[$₹€£]?\s*(\d+(?:\.\d+)?)\s*(?:m|million)\b", lower)
    if m_m:
        return float(m_m.group(1)) * 1_000_000.0
    m_num = re.search(r"[$₹€£]\s*(\d+(?:,\d{3})*(?:\.\d+)?)", q)
    if m_num:
        return float(m_num.group(1).replace(",", ""))
    return None


def answer_marketing_question(
    db: Session,
    workspace_id: str,
    dataset_id: Optional[str],
    currency: str,
    question: str,
    history: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    tools = MarketingDataTools(db, workspace_id, dataset_id, currency)
    if tools.df.empty:
        return {
            "answer": "I don't see any processed campaign dataset in this workspace yet. Please upload a CSV file (or load the synthetic demo dataset) first so I can answer questions grounded in your actual numbers.",
            "tool_calls": [],
            "data_citations": {},
            "mode": "deterministic_fallback",
        }

    q_lower = question.lower()
    tool_calls: List[Dict[str, Any]] = []
    citations: Dict[str, Any] = {}

    overall = tools.get_overall_performance()
    tool_calls.append({"tool": "get_overall_performance", "status": "ok"})
    channels = tools.get_channel_performance()
    tool_calls.append({"tool": "get_channel_performance", "status": "ok"})
    campaigns = tools.get_campaign_performance()
    tool_calls.append({"tool": "get_campaign_performance", "status": "ok"})

    citations["overall"] = overall
    citations["top_channels"] = channels[:6]

    # Conditional tool execution based on user intent
    budget_val = _extract_budget_from_query(question)
    sim_result = None
    pct_match = re.search(r"(increase|decrease|raise|cut|reduce).*?(\d+(?:\.\d+)?)\s*%", q_lower)
    if budget_val or pct_match or "budget" in q_lower or "allocation" in q_lower:
        cur_monthly = sum(c["total_spend"] for c in channels) * (30.0 / max(1, int(tools.df["date"].nunique())))
        if budget_val:
            target_b = budget_val
        elif pct_match:
            pct = float(pct_match.group(2)) / 100.0
            sign = -1.0 if pct_match.group(1) in ("decrease", "cut", "reduce") else 1.0
            target_b = max(100.0, cur_monthly * (1.0 + sign * pct))
        else:
            target_b = max(100.0, cur_monthly)
        sim_result = tools.simulate_budget_allocation(target_b, objective="revenue")
        tool_calls.append({"tool": "simulate_budget_allocation", "args": {"total_budget": round(target_b, 2)}, "status": "ok"})
        citations["budget_simulation"] = {
            "total_budget": sim_result.get("total_budget"),
            "current_plan": sim_result.get("current_plan"),
            "recommended_plan": sim_result.get("recommended_plan"),
        }

    rev_fc = None
    cust_fc = None
    if any(w in q_lower for w in ["forecast", "predict", "next month", "expect", "future", "project"]):
        rev_fc = tools.get_revenue_forecast()
        cust_fc = tools.get_customer_acquisition_forecast()
        tool_calls.append({"tool": "get_revenue_forecast", "status": "ok"})
        tool_calls.append({"tool": "get_customer_acquisition_forecast", "status": "ok"})
        citations["revenue_forecast"] = rev_fc
        citations["customers_forecast"] = cust_fc

    dq = None
    if any(w in q_lower for w in ["quality", "missing", "error", "validation", "duplicate"]):
        dq = tools.get_data_quality_report()
        tool_calls.append({"tool": "get_data_quality_report", "status": "ok"})
        citations["data_quality"] = dq

    # If LLM configured, synthesize answer using tool outputs strictly
    if is_llm_available():
        context_payload = {
            "currency": currency,
            "overall": overall,
            "channels": channels[:8],
            "campaigns_top5": campaigns[:5],
            "campaigns_bottom5": campaigns[-5:] if len(campaigns) > 5 else campaigns,
            "budget_simulation": sim_result.get("recommended_plan") if sim_result else None,
            "budget_current": sim_result.get("current_plan") if sim_result else None,
            "revenue_forecast": rev_fc,
            "customers_forecast": cust_fc,
            "data_quality": dq,
        }
        hist_text = ""
        if history:
            hist_text = "\n".join(f"{h['role'].upper()}: {h['content']}" for h in history[-4:]) + "\n"
        llm_answer = call_llm_text(
            system_prompt=(
                "You are AdWise, an AI Marketing Intelligence Assistant. Answer the user's question "
                "using ONLY the verified metrics and tool outputs provided. Cite exact numbers, explain "
                "briefly, clearly flag predictions as estimates, and never fabricate data."
            ),
            user_prompt=f"{hist_text}Verified Data:\n{json.dumps(context_payload, default=str)}\n\nQuestion: {question}",
        )
        if llm_answer:
            return {
                "answer": llm_answer,
                "tool_calls": tool_calls,
                "data_citations": citations,
                "mode": "llm",
            }

    # Deterministic, data-grounded fallback response
    lines: List[str] = []
    if any(w in q_lower for w in ["stop", "pause", "worst", "losing", "waste", "underperform"]):
        losing = [c for c in campaigns if c.get("roas") is not None and c["roas"] < 1.0]
        bottom = sorted([c for c in campaigns if c.get("roas") is not None], key=lambda x: x["roas"])[:3]
        if losing:
            lines.append(f"**{len(losing)} campaign(s) are currently below 1.0x ROAS (losing money):**")
            for c in losing[:5]:
                lines.append(
                    f"- **{c['campaign_name']}** ({c['channel']}): Spend {currency} {c['total_spend']:,.2f}, Revenue {currency} {c['total_revenue']:,.2f}, ROAS **{c['roas']:.2f}x**"
                    + (f", CAC {currency} {c['cac']:,.2f}" if c.get("cac") else "")
                )
        elif bottom:
            lines.append("No campaigns are below 1.0x ROAS. The lowest-performing campaigns by ROAS are:")
            for c in bottom:
                lines.append(f"- **{c['campaign_name']}** ({c['channel']}): ROAS **{c['roas']:.2f}x**, Spend {currency} {c['total_spend']:,.2f}")
    elif "cac" in q_lower or "cost" in q_lower or "expensive" in q_lower:
        with_cac = sorted([c for c in channels if c.get("cac") is not None], key=lambda x: x["cac"], reverse=True)
        if with_cac:
            lines.append(f"Your blended CAC is **{currency} {overall['cac']:,.2f}** across {overall.get('total_customers', 0):,.0f} acquired customers.")
            lines.append("\n**Channel CAC Breakdown (highest to lowest):**")
            for c in with_cac:
                lines.append(
                    f"- **{c['channel']}**: CAC **{currency} {c['cac']:,.2f}** | Conv Rate: {c['conversion_rate']:.2f}% | ROAS: {c['roas']:.2f}x"
                    if c.get("conversion_rate") is not None and c.get("roas") is not None
                    else f"- **{c['channel']}**: CAC **{currency} {c['cac']:,.2f}**"
                )
            lines.append("\n**Ways to reduce CAC:** shift spend away from high-CAC/low-ROAS campaigns, refresh creatives on declining campaigns, and improve landing page conversion rates.")
        else:
            lines.append("Customer acquisition counts are missing in this dataset, so CAC cannot be calculated safely.")
    elif sim_result and ("budget" in q_lower or "increase" in q_lower or "decrease" in q_lower or "allocate" in q_lower or "allocation" in q_lower or budget_val):
        rp = sim_result["recommended_plan"]
        cp = sim_result["current_plan"]
        lines.append(f"Simulated an optimized monthly budget of **{currency} {sim_result['total_budget']:,.2f}** (using diminishing-returns curves):")
        lines.append(
            f"- **Current Plan**: Spend {currency} {cp['total_spend']:,.2f} → Expected Revenue {currency} {cp['expected_revenue']:,.2f}, "
            f"Customers {cp['expected_customers']:,.0f}, ROAS {cp['expected_roas']:.2f}x"
        )
        lines.append(
            f"- **Recommended Plan**: Spend {currency} {rp['total_spend']:,.2f} → Expected Revenue **{currency} {rp['expected_revenue']:,.2f}**, "
            f"Customers **{rp['expected_customers']:,.0f}**, ROAS **{rp['expected_roas']:.2f}x**"
        )
        lines.append("\n**Top Recommended Channel Allocations:**")
        for row in sim_result["channel_allocations"][:5]:
            lines.append(f"- **{row['channel']}**: {currency} {row['recommended_spend']:,.2f} ({row['recommended_share_pct']:.1f}% share)")
        lines.append("\n*Note: These are modeled estimates with uncertainty bands, not guaranteed outcomes.*")
    elif rev_fc or cust_fc:
        if rev_fc and rev_fc.get("available"):
            s = rev_fc["summary"]
            lines.append(f"**Revenue Forecast ({s['horizon_days']} days, {rev_fc['model_name']}):** {currency} **{s['total_predicted']:,.2f}** (range {currency} {s['total_lower']:,.2f}–{currency} {s['total_upper']:,.2f}).")
        else:
            lines.append("No revenue forecast has been trained yet. Open the **Forecasting** page and run model training.")
        if cust_fc and cust_fc.get("available"):
            s = cust_fc["summary"]
            lines.append(f"**Customer Acquisition Forecast ({s['horizon_days']} days, {cust_fc['model_name']}):** **{s['total_predicted']:,.0f}** customers (range {s['total_lower']:,.0f}–{s['total_upper']:,.0f}).")
    else:
        best_rev = max(channels, key=lambda x: x["total_revenue"]) if channels else None
        best_roas = max([c for c in channels if c.get("roas") is not None], key=lambda x: x["roas"], default=None)
        lines.append("**Workspace Marketing Performance Summary (Verified Python Analytics):**")
        lines.append(f"- Total Spend: **{currency} {overall['total_spend']:,.2f}**")
        lines.append(f"- Total Revenue: **{currency} {overall['total_revenue']:,.2f}**")
        if overall.get("roas") is not None:
            lines.append(f"- Blended ROAS: **{overall['roas']:.2f}x**")
        if overall.get("total_customers") is not None:
            lines.append(f"- Customers Acquired: **{overall['total_customers']:,.0f}** (CAC: **{currency} {overall['cac']:,.2f}**)")
        if best_rev:
            lines.append(f"- Highest Revenue Channel: **{best_rev['channel']}** ({currency} {best_rev['total_revenue']:,.2f})")
        if best_roas:
            lines.append(f"- Best ROAS Channel: **{best_roas['channel']}** ({best_roas['roas']:.2f}x)")

    lines.append("\n*Mode: Deterministic tool-grounded response (configure an LLM API key to enable conversational LiteLLM synthesis).*")

    return {
        "answer": "\n".join(lines),
        "tool_calls": tool_calls,
        "data_citations": citations,
        "mode": "deterministic_fallback",
    }
