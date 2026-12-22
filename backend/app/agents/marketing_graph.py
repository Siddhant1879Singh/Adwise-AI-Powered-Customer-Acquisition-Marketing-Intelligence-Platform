import json
import operator
from typing import Annotated, Any, Dict, List, Optional, TypedDict

from langgraph.graph import END, StateGraph

from app.agents.llm_client import call_llm_structured, is_llm_available
from app.core.config import get_settings
from app.schemas.api_schemas import AgentFinding, ExecutiveReportOutput, PrioritizedRecommendation


class AdWiseGraphState(TypedDict, total=False):
    workspace_id: str
    dataset_id: str
    currency: str
    mode: str  # "llm" or "deterministic_fallback"
    llm_model: Optional[str]
    data_quality: Dict[str, Any]
    overview: Dict[str, Any]
    forecast_customers: Optional[Dict[str, Any]]
    forecast_revenue: Optional[Dict[str, Any]]
    optimization: Optional[Dict[str, Any]]
    data_analyst_output: Dict[str, Any]
    campaign_performance_output: Dict[str, Any]
    acquisition_intelligence_output: Dict[str, Any]
    forecasting_agent_output: Dict[str, Any]
    optimization_agent_output: Dict[str, Any]
    final_report: Dict[str, Any]
    execution_trace: Annotated[List[Dict[str, Any]], operator.add]
    error: Optional[str]


def _node_data_analyst(state: AdWiseGraphState) -> Dict[str, Any]:
    dq = state.get("data_quality") or {}
    ov = state.get("overview") or {}
    m = ov.get("metrics") or {}
    ins = ov.get("insights") or {}
    cur = state.get("currency", "USD")

    if state.get("mode") == "llm":
        llm_res = call_llm_structured(
            system_prompt=(
                "You are AdWise's Data Analyst Agent. Review dataset quality, verified metrics, "
                "and unusual patterns. Never recalculate numbers."
            ),
            user_prompt=json.dumps({
                "currency": cur,
                "data_quality_score": dq.get("quality_score"),
                "row_count": dq.get("row_count"),
                "warnings": dq.get("warnings", [])[:5],
                "overall_metrics": m,
                "anomalies": ins.get("anomalies", [])[:5],
            }, default=str),
            response_model=AgentFinding,
        )
        if llm_res:
            return {
                "data_analyst_output": llm_res.model_dump(),
                "execution_trace": [{"node": "data_analyst_agent", "status": "completed", "mode": "llm"}],
            }

    # Transparent deterministic fallback
    q_score = dq.get("quality_score", "N/A")
    key_points = [
        f"Dataset spans {ov.get('date_start', 'N/A')} to {ov.get('date_end', 'N/A')} across {m.get('record_count', 0)} processed record(s).",
        f"Total verified spend: {cur} {m.get('total_spend', 0):,.2f}; total revenue: {cur} {m.get('total_revenue', 0):,.2f}.",
        f"Overall ROAS: {m['roas']:.2f}x" if m.get("roas") is not None else "Overall ROAS: unavailable (zero spend).",
        f"Data quality score: {q_score}/100 with {len(dq.get('warnings', []))} warning(s).",
    ]
    if ins.get("anomalies"):
        key_points.append(f"Detected {len(ins['anomalies'])} daily spend anomaly event(s) (>2.5σ from mean).")

    warnings = [w.get("message", "") for w in dq.get("warnings", [])[:4] if w.get("message")]
    finding = AgentFinding(
        agent_name="Data Analyst Agent",
        title="Data Quality & Baseline Metrics Assessment",
        summary=(
            f"Verified {m.get('record_count', 0)} campaign records with a data quality score of {q_score}/100. "
            f"All financial metrics were computed deterministically by the Python analytics engine."
        ),
        key_points=key_points,
        metrics_cited={
            "total_spend": m.get("total_spend"),
            "total_revenue": m.get("total_revenue"),
            "roas": m.get("roas"),
            "quality_score": q_score,
        },
        warnings=warnings,
        confidence="high" if isinstance(q_score, (int, float)) and q_score >= 80 else "medium",
    )
    return {
        "data_analyst_output": finding.model_dump(),
        "execution_trace": [{"node": "data_analyst_agent", "status": "completed", "mode": "deterministic_fallback"}],
    }


def _node_campaign_performance(state: AdWiseGraphState) -> Dict[str, Any]:
    ov = state.get("overview") or {}
    channels = ov.get("channels") or []
    campaigns = ov.get("campaigns") or []
    ins = ov.get("insights") or {}
    cur = state.get("currency", "USD")

    if state.get("mode") == "llm":
        llm_res = call_llm_structured(
            system_prompt=(
                "You are AdWise's Campaign Performance Agent. Analyze channel and campaign rankings, "
                "highlight losing campaigns, and identify optimization opportunities."
            ),
            user_prompt=json.dumps({
                "currency": cur,
                "channels": channels[:8],
                "top_campaigns": campaigns[:5],
                "losing_campaigns": ins.get("losing_campaigns", [])[:5],
                "declining_campaigns": ins.get("declining_campaigns", [])[:5],
            }, default=str),
            response_model=AgentFinding,
        )
        if llm_res:
            return {
                "campaign_performance_output": llm_res.model_dump(),
                "execution_trace": [{"node": "campaign_performance_agent", "status": "completed", "mode": "llm"}],
            }

    best_ch = ins.get("best_channel_by_roas")
    best_rev_ch = ins.get("best_channel_by_revenue")
    losing = ins.get("losing_campaigns", [])
    declining = ins.get("declining_campaigns", [])
    key_points = []
    if best_rev_ch:
        ch_obj = next((c for c in channels if c["channel"] == best_rev_ch), None)
        if ch_obj:
            key_points.append(
                f"Top revenue channel: {best_rev_ch} ({cur} {ch_obj['total_revenue']:,.2f}, {ch_obj['revenue_share_pct']:.1f}% share)."
            )
    if best_ch:
        ch_obj = next((c for c in channels if c["channel"] == best_ch), None)
        if ch_obj and ch_obj.get("roas") is not None:
            key_points.append(f"Highest ROAS channel: {best_ch} at {ch_obj['roas']:.2f}x.")
    if losing:
        wasted = sum(c["total_spend"] for c in losing)
        names = ", ".join(c["campaign_name"] for c in losing[:3])
        key_points.append(f"{len(losing)} losing campaign(s) below 1.0x ROAS ({cur} {wasted:,.2f} spend): {names}.")
    else:
        key_points.append("No campaigns are currently operating below 1.0x ROAS.")
    if declining:
        names = ", ".join(c["campaign_name"] for c in declining[:3])
        key_points.append(f"{len(declining)} campaign(s) declined by 10%+ in ROAS vs first half: {names}.")

    finding = AgentFinding(
        agent_name="Campaign Performance Agent",
        title="Channel & Campaign Efficiency Review",
        summary=(
            f"Evaluated {len(campaigns)} campaigns across {len(channels)} normalized marketing channels. "
            f"Identified {len(losing)} loss-making and {len(declining)} declining campaign(s)."
        ),
        key_points=key_points,
        metrics_cited={
            "best_channel_by_revenue": best_rev_ch,
            "best_channel_by_roas": best_ch,
            "losing_campaign_count": len(losing),
            "declining_campaign_count": len(declining),
        },
        warnings=[f"Review high-spend underperforming campaign: {c['campaign_name']}" for c in ins.get("high_spend_low_conversion", [])[:3]],
        confidence="high",
    )
    return {
        "campaign_performance_output": finding.model_dump(),
        "execution_trace": [{"node": "campaign_performance_agent", "status": "completed", "mode": "deterministic_fallback"}],
    }


def _node_acquisition_intelligence(state: AdWiseGraphState) -> Dict[str, Any]:
    ov = state.get("overview") or {}
    m = ov.get("metrics") or {}
    channels = ov.get("channels") or []
    ins = ov.get("insights") or {}
    cur = state.get("currency", "USD")

    if state.get("mode") == "llm":
        llm_res = call_llm_structured(
            system_prompt=(
                "You are AdWise's Customer Acquisition Intelligence Agent. Analyze CAC, conversion funnels, "
                "and suggest concrete ways to lower acquisition cost using only verified metrics."
            ),
            user_prompt=json.dumps({
                "currency": cur,
                "overall": m,
                "channels": channels[:8],
                "most_expensive_channel_cac": ins.get("most_expensive_channel_cac"),
            }, default=str),
            response_model=AgentFinding,
        )
        if llm_res:
            return {
                "acquisition_intelligence_output": llm_res.model_dump(),
                "execution_trace": [{"node": "acquisition_intelligence_agent", "status": "completed", "mode": "llm"}],
            }

    worst_cac_ch = ins.get("most_expensive_channel_cac")
    channels_with_cac = sorted([c for c in channels if c.get("cac") is not None], key=lambda x: x["cac"])
    best_cac = channels_with_cac[0] if channels_with_cac else None
    worst_cac = channels_with_cac[-1] if channels_with_cac else None

    key_points = [
        f"Total customers acquired: {m['total_customers']:,.0f}" if m.get("total_customers") is not None else "Customer acquisition count not present in dataset.",
        f"Blended CAC: {cur} {m['cac']:,.2f}" if m.get("cac") is not None else "Blended CAC: unavailable.",
        f"Blended conversion rate: {m['conversion_rate']:.2f}%" if m.get("conversion_rate") is not None else "Conversion rate: unavailable.",
        f"Revenue per customer: {cur} {m['revenue_per_customer']:,.2f}" if m.get("revenue_per_customer") is not None else "Revenue per customer: unavailable.",
    ]
    if best_cac and worst_cac and best_cac["channel"] != worst_cac["channel"]:
        ratio = worst_cac["cac"] / max(0.01, best_cac["cac"])
        key_points.append(
            f"{worst_cac['channel']} CAC ({cur} {worst_cac['cac']:,.2f}) is {ratio:.1f}x higher than {best_cac['channel']} ({cur} {best_cac['cac']:,.2f})."
        )

    finding = AgentFinding(
        agent_name="Customer Acquisition Intelligence Agent",
        title="Funnel Efficiency & CAC Diagnostics",
        summary=(
            f"Analyzed customer acquisition funnel across {len(channels)} channels. "
            + (f"Most expensive channel by CAC is {worst_cac_ch}." if worst_cac_ch else "Insufficient customer counts for CAC ranking.")
        ),
        key_points=key_points,
        metrics_cited={
            "total_customers": m.get("total_customers"),
            "cac": m.get("cac"),
            "conversion_rate": m.get("conversion_rate"),
            "revenue_per_customer": m.get("revenue_per_customer"),
        },
        warnings=(
            [f"Revenue minus ad spend is labeled as: {m.get('profit_label')}."]
            if m.get("profit_label") else []
        ),
        confidence="high" if m.get("total_customers") else "low",
    )
    return {
        "acquisition_intelligence_output": finding.model_dump(),
        "execution_trace": [{"node": "acquisition_intelligence_agent", "status": "completed", "mode": "deterministic_fallback"}],
    }


def _node_forecasting_agent(state: AdWiseGraphState) -> Dict[str, Any]:
    fc = state.get("forecast_customers") or {}
    fr = state.get("forecast_revenue") or {}
    cur = state.get("currency", "USD")

    if state.get("mode") == "llm":
        llm_res = call_llm_structured(
            system_prompt=(
                "You are AdWise's Forecasting Agent. Interpret ONLY the actual ML pipeline outputs "
                "and highlight uncertainty and limitations. Never invent forecasts."
            ),
            user_prompt=json.dumps({
                "currency": cur,
                "customers_forecast": fc.get("summary"),
                "customers_model": fc.get("model_name"),
                "customers_metrics": fc.get("metrics"),
                "revenue_forecast": fr.get("summary"),
                "revenue_model": fr.get("model_name"),
                "revenue_metrics": fr.get("metrics"),
                "limitations": (fc.get("limitations") or []) + (fr.get("limitations") or []),
            }, default=str),
            response_model=AgentFinding,
        )
        if llm_res:
            return {
                "forecasting_agent_output": llm_res.model_dump(),
                "execution_trace": [{"node": "forecasting_agent", "status": "completed", "mode": "llm"}],
            }

    key_points = []
    if fc.get("summary", {}).get("total_predicted") is not None:
        s = fc["summary"]
        key_points.append(
            f"Projected {s['horizon_days']}-day customer acquisition: {s['total_predicted']:,.0f} "
            f"(range {s.get('total_lower', 0):,.0f}–{s.get('total_upper', 0):,.0f}) via {fc.get('model_name')}."
        )
    if fr.get("summary", {}).get("total_predicted") is not None:
        s = fr["summary"]
        key_points.append(
            f"Projected {s['horizon_days']}-day revenue: {cur} {s['total_predicted']:,.2f} "
            f"(range {cur} {s.get('total_lower', 0):,.2f}–{cur} {s.get('total_upper', 0):,.2f}) via {fr.get('model_name')}."
        )
    if fr.get("metrics", {}).get("rmse") is not None:
        key_points.append(
            f"Revenue holdout RMSE: {fr['metrics']['rmse']:,.2f}, MAE: {fr['metrics']['mae']:,.2f}."
        )
    if not key_points:
        key_points.append("No trained forecasts available yet. Run the ML Forecasting pipeline for predictions.")

    limitations = list(dict.fromkeys((fc.get("limitations") or []) + (fr.get("limitations") or [])))
    finding = AgentFinding(
        agent_name="Forecasting Agent",
        title="ML Acquisition & Revenue Outlook",
        summary="Synthesized verified outputs from the chronological ML forecasting pipeline including prediction intervals and limitations.",
        key_points=key_points,
        metrics_cited={
            "customers_predicted": fc.get("summary", {}).get("total_predicted"),
            "revenue_predicted": fr.get("summary", {}).get("total_predicted"),
            "revenue_model": fr.get("model_name"),
            "customers_model": fc.get("model_name"),
        },
        warnings=limitations[:4],
        confidence="high" if fr.get("status") == "completed" else "low",
    )
    return {
        "forecasting_agent_output": finding.model_dump(),
        "execution_trace": [{"node": "forecasting_agent", "status": "completed", "mode": "deterministic_fallback"}],
    }


def _node_optimization_agent(state: AdWiseGraphState) -> Dict[str, Any]:
    opt = state.get("optimization") or {}
    cur = state.get("currency", "USD")

    if state.get("mode") == "llm":
        llm_res = call_llm_structured(
            system_prompt=(
                "You are AdWise's Budget Optimization Agent. Explain the constrained optimization result, "
                "reallocation trade-offs, and diminishing returns assumptions."
            ),
            user_prompt=json.dumps({
                "currency": cur,
                "current_plan": opt.get("current_plan"),
                "recommended_plan": opt.get("recommended_plan"),
                "lift_vs_current": opt.get("lift_vs_current"),
                "top_shifts": opt.get("channel_allocations", [])[:6],
            }, default=str),
            response_model=AgentFinding,
        )
        if llm_res:
            return {
                "optimization_agent_output": llm_res.model_dump(),
                "execution_trace": [{"node": "budget_optimization_agent", "status": "completed", "mode": "llm"}],
            }

    cp = opt.get("current_plan") or {}
    rp = opt.get("recommended_plan") or {}
    lift = opt.get("lift_vs_current") or {}
    allocs = opt.get("channel_allocations") or []
    key_points = []
    if rp:
        key_points.append(
            f"Recommended plan keeps total spend at {cur} {rp.get('total_spend', 0):,.2f} "
            f"with modeled expected revenue of {cur} {rp.get('expected_revenue', 0):,.2f} "
            f"(vs {cur} {cp.get('expected_revenue', 0):,.2f} current)."
        )
    if lift.get("revenue_delta_pct") is not None:
        key_points.append(
            f"Modeled revenue lift: {lift['revenue_delta_pct']:+.1f}% ({cur} {lift['revenue_delta']:+,.2f})."
        )
    increases = sorted([a for a in allocs if a.get("spend_delta", 0) > 0], key=lambda x: x["spend_delta"], reverse=True)
    decreases = sorted([a for a in allocs if a.get("spend_delta", 0) < 0], key=lambda x: x["spend_delta"])
    if increases:
        key_points.append(f"Primary scale-up opportunity: {increases[0]['channel']} ({cur} {increases[0]['spend_delta']:+,.2f}/mo).")
    if decreases:
        key_points.append(f"Primary trim candidate: {decreases[0]['channel']} ({cur} {decreases[0]['spend_delta']:+,.2f}/mo).")

    finding = AgentFinding(
        agent_name="Budget Optimization Agent",
        title="Constrained Budget Reallocation Plan",
        summary="Evaluated channel-specific diminishing-returns curves under min/max spend constraints to propose an optimal mix.",
        key_points=key_points,
        metrics_cited={
            "expected_revenue_lift": lift.get("revenue_delta"),
            "recommended_roas": rp.get("expected_roas"),
            "recommended_cac": rp.get("expected_cac"),
        },
        warnings=opt.get("assumptions", [])[:3],
        confidence="medium",
    )
    return {
        "optimization_agent_output": finding.model_dump(),
        "execution_trace": [{"node": "budget_optimization_agent", "status": "completed", "mode": "deterministic_fallback"}],
    }


def _node_strategist(state: AdWiseGraphState) -> Dict[str, Any]:
    ov = state.get("overview") or {}
    m = ov.get("metrics") or {}
    ins = ov.get("insights") or {}
    opt = state.get("optimization") or {}
    cur = state.get("currency", "USD")

    if state.get("mode") == "llm":
        llm_res = call_llm_structured(
            system_prompt=(
                "You are AdWise's Marketing Strategist Agent. Synthesize specialist findings into a crisp "
                "executive report with prioritized, actionable business recommendations. Never fabricate numbers."
            ),
            user_prompt=json.dumps({
                "currency": cur,
                "data_analyst": state.get("data_analyst_output"),
                "campaign_performance": state.get("campaign_performance_output"),
                "acquisition_intelligence": state.get("acquisition_intelligence_output"),
                "forecasting": state.get("forecasting_agent_output"),
                "optimization": state.get("optimization_agent_output"),
            }, default=str),
            response_model=ExecutiveReportOutput,
        )
        if llm_res:
            return {
                "final_report": llm_res.model_dump(),
                "execution_trace": [{"node": "marketing_strategist_agent", "status": "completed", "mode": "llm"}],
            }

    # Build deterministic executive report grounded in verified metrics
    best_roas = ins.get("best_channel_by_roas")
    best_rev = ins.get("best_channel_by_revenue")
    worst_cac = ins.get("most_expensive_channel_cac")
    losing = ins.get("losing_campaigns", [])
    declining = ins.get("declining_campaigns", [])
    lift = opt.get("lift_vs_current") or {}

    recs: List[PrioritizedRecommendation] = []
    p = 1
    if losing:
        wasted = sum(c["total_spend"] for c in losing)
        recs.append(PrioritizedRecommendation(
            priority=p,
            title=f"Pause or restructure {len(losing)} sub-1.0x ROAS campaign(s)",
            category="Cost Control",
            action=f"Audit and cap spend on {', '.join(c['campaign_name'] for c in losing[:3])}. Test tighter targeting, creative refresh, or landing page fixes before scaling.",
            rationale=f"These campaigns spent {cur} {wasted:,.2f} while returning less than 1.0x revenue.",
            expected_impact=f"Reallocates up to {cur} {wasted:,.2f} away from negative-return activity.",
            effort="low",
        ))
        p += 1

    if best_roas and opt.get("channel_allocations"):
        inc = [a for a in opt["channel_allocations"] if a.get("spend_delta", 0) > 0]
        top_inc = inc[0] if inc else None
        if top_inc:
            recs.append(PrioritizedRecommendation(
                priority=p,
                title=f"Shift budget toward {top_inc['channel']} under diminishing-returns guardrails",
                category="Budget Reallocation",
                action=f"Gradually increase {top_inc['channel']} monthly spend by {cur} {top_inc['spend_delta']:,.2f} while monitoring marginal CAC.",
                rationale=f"Optimizer projects higher total efficiency without exceeding current budget constraints.",
                expected_impact=(
                    f"Modeled revenue lift of {lift['revenue_delta_pct']:+.1f}% ({cur} {lift['revenue_delta']:+,.2f}/mo)."
                    if lift.get("revenue_delta_pct") is not None else "Improved portfolio ROAS."
                ),
                effort="medium",
            ))
            p += 1

    if worst_cac:
        recs.append(PrioritizedRecommendation(
            priority=p,
            title=f"Improve funnel conversion efficiency on {worst_cac}",
            category="CAC Reduction",
            action=f"Audit click-to-lead and lead-to-customer drop-off on {worst_cac}, align ad messaging with landing pages, and test high-intent audience segments.",
            rationale=f"{worst_cac} currently carries the highest customer acquisition cost in the workspace.",
            expected_impact="Lower blended CAC and stronger payback period.",
            effort="medium",
        ))
        p += 1

    if declining:
        recs.append(PrioritizedRecommendation(
            priority=p,
            title=f"Refresh creative for {len(declining)} declining campaign(s)",
            category="Creative & Fatigue",
            action=f"Rotate ad creatives and check audience frequency on {', '.join(c['campaign_name'] for c in declining[:3])}.",
            rationale="ROAS dropped 10%+ in the second half of the reporting window.",
            expected_impact="Stabilizes conversion efficiency and halts performance decay.",
            effort="low",
        ))
        p += 1

    recs.append(PrioritizedRecommendation(
        priority=p,
        title="Adopt weekly holdout testing & attribution hygiene",
        category="Measurement",
        action="Track COGS/contribution margin in future uploads and maintain consistent channel naming to sharpen ML forecasts.",
        rationale="Enables true contribution-profit optimization instead of simplified revenue-minus-spend estimates.",
        expected_impact="Higher forecast reliability and more accurate ROI decisions.",
        effort="high",
    ))

    key_wins = []
    if best_rev:
        key_wins.append(f"{best_rev} leads total revenue contribution.")
    if best_roas:
        key_wins.append(f"{best_roas} delivers the strongest return on ad spend.")
    if m.get("roas") and m["roas"] >= 2.0:
        key_wins.append(f"Account maintains healthy blended ROAS of {m['roas']:.2f}x.")

    key_risks = []
    if losing:
        key_risks.append(f"{len(losing)} campaign(s) are operating below break-even (1.0x ROAS).")
    if declining:
        key_risks.append(f"{len(declining)} campaign(s) show significant second-half ROAS deterioration.")
    if worst_cac:
        key_risks.append(f"{worst_cac} exhibits elevated CAC relative to other channels.")

    exec_summary = (
        f"Across {ov.get('date_start', 'N/A')} to {ov.get('date_end', 'N/A')}, total advertising spend was "
        f"{cur} {m.get('total_spend', 0):,.2f}, generating {cur} {m.get('total_revenue', 0):,.2f} in attributed revenue "
        + (f"(ROAS {m['roas']:.2f}x)" if m.get("roas") is not None else "")
        + (f" and {m['total_customers']:,.0f} acquired customers (CAC {cur} {m['cac']:,.2f}). " if m.get("total_customers") and m.get("cac") else ". ")
        + (f"{best_rev} is the top revenue engine while {best_roas} is the most efficient by ROAS. " if best_rev and best_roas else "")
        + "Note: This synthesis ran in deterministic fallback mode because no external LLM API key is configured; all numbers are verified Python outputs."
    )

    report = ExecutiveReportOutput(
        headline=f"Marketing Intelligence Report — {ov.get('date_start', '')} to {ov.get('date_end', '')}".strip(" —"),
        executive_summary=exec_summary,
        key_wins=key_wins or ["Baseline dataset successfully validated and analyzed."],
        key_risks=key_risks or ["No acute performance risks detected."],
        recommendations=recs,
        data_limitations=[
            m.get("profit_label", "Profit shown as simplified contribution estimate."),
            "Forecasts and budget simulations represent modeled estimates, not guaranteed outcomes.",
            "Set an LLM provider API key (OPENAI_API_KEY, ANTHROPIC_API_KEY, GEMINI_API_KEY, etc.) to enable live LLM narrative synthesis via LiteLLM.",
        ],
    )
    return {
        "final_report": report.model_dump(),
        "execution_trace": [{"node": "marketing_strategist_agent", "status": "completed", "mode": "deterministic_fallback"}],
    }


def _route_after_quality(state: AdWiseGraphState) -> str:
    if state.get("overview", {}).get("metrics", {}).get("record_count", 0) == 0:
        return "strategist"
    return "data_analyst"


def build_marketing_graph():
    workflow = StateGraph(AdWiseGraphState)

    workflow.add_node("data_analyst", _node_data_analyst)
    workflow.add_node("campaign_performance", _node_campaign_performance)
    workflow.add_node("acquisition_intelligence", _node_acquisition_intelligence)
    workflow.add_node("forecasting", _node_forecasting_agent)
    workflow.add_node("optimization", _node_optimization_agent)
    workflow.add_node("strategist", _node_strategist)

    workflow.set_entry_point("data_analyst")
    # Fan out specialist agents after initial data analysis
    workflow.add_edge("data_analyst", "campaign_performance")
    workflow.add_edge("data_analyst", "acquisition_intelligence")
    workflow.add_edge("campaign_performance", "forecasting")
    workflow.add_edge("acquisition_intelligence", "optimization")
    workflow.add_edge("forecasting", "strategist")
    workflow.add_edge("optimization", "strategist")
    workflow.add_edge("strategist", END)

    return workflow.compile()


def run_marketing_intelligence_workflow(
    workspace_id: str,
    dataset_id: str,
    currency: str,
    data_quality: Dict[str, Any],
    overview: Dict[str, Any],
    forecast_customers: Optional[Dict[str, Any]] = None,
    forecast_revenue: Optional[Dict[str, Any]] = None,
    optimization: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    llm_ok = is_llm_available()
    settings = get_settings()
    mode = "llm" if llm_ok else "deterministic_fallback"

    initial_state: AdWiseGraphState = {
        "workspace_id": workspace_id,
        "dataset_id": dataset_id,
        "currency": currency,
        "mode": mode,
        "llm_model": settings.LLM_MODEL if llm_ok else None,
        "data_quality": data_quality,
        "overview": overview,
        "forecast_customers": forecast_customers,
        "forecast_revenue": forecast_revenue,
        "optimization": optimization,
        "execution_trace": [
            {"node": "data_ingestion", "status": "completed", "mode": "deterministic"},
            {"node": "data_quality_validation", "status": "completed", "mode": "deterministic"},
            {"node": "analytics_engine", "status": "completed", "mode": "deterministic"},
        ],
    }

    graph = build_marketing_graph()
    result = graph.invoke(initial_state)

    return {
        "mode": mode,
        "llm_model": settings.LLM_MODEL if llm_ok else None,
        "agent_outputs": {
            "data_analyst": result.get("data_analyst_output"),
            "campaign_performance": result.get("campaign_performance_output"),
            "acquisition_intelligence": result.get("acquisition_intelligence_output"),
            "forecasting": result.get("forecasting_agent_output"),
            "optimization": result.get("optimization_agent_output"),
        },
        "final_report": result.get("final_report"),
        "execution_trace": result.get("execution_trace", []),
    }
