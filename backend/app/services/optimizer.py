import math
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from app.services.data_pipeline import safe_div


def _fit_channel_curves(df: pd.DataFrame) -> Dict[str, Dict[str, Any]]:
    """
    Fit concave diminishing-returns response curves per channel:
      y(spend) = alpha * (spend ^ beta), with 0.45 <= beta <= 0.88
    using historical monthly/period spend and outcomes with safe Bayesian-like shrinkage.
    """
    curves: Dict[str, Dict[str, Any]] = {}
    if df.empty:
        return curves

    work = df.copy()
    days_total = max(1, int(work["date"].nunique()))
    month_scale = 30.0 / days_total

    for channel, grp in work.groupby("channel"):
        spend_total = float(grp["spend"].sum())
        if spend_total <= 0:
            continue

        rev_total = float(grp["revenue"].sum())
        cust_total = float(grp["customers_acquired"].dropna().sum()) if grp["customers_acquired"].notna().any() else 0.0
        conv_total = float(grp["conversions"].dropna().sum()) if grp["conversions"].notna().any() else cust_total

        current_monthly_spend = max(10.0, spend_total * month_scale)
        monthly_rev = rev_total * month_scale
        monthly_cust = cust_total * month_scale
        monthly_conv = conv_total * month_scale

        # Estimate elasticity beta from daily spend vs revenue log-log regression when enough variance exists
        beta = 0.76
        uncertainty = 0.18
        daily = grp.groupby("date").agg(spend=("spend", "sum"), revenue=("revenue", "sum")).reset_index()
        daily = daily[(daily["spend"] > 0) & (daily["revenue"] > 0)]
        if len(daily) >= 15 and daily["spend"].std() > 0:
            log_s = np.log(daily["spend"].values)
            log_r = np.log(daily["revenue"].values)
            slope, _ = np.polyfit(log_s, log_r, 1)
            # Shrink towards 0.76 for numerical stability and realistic diminishing returns
            shrunk = 0.55 * float(slope) + 0.45 * 0.76
            beta = float(np.clip(shrunk, 0.48, 0.88))
            uncertainty = float(np.clip(0.10 + 0.25 / math.sqrt(len(daily)), 0.10, 0.28))

        alpha_rev = monthly_rev / (current_monthly_spend ** beta) if monthly_rev > 0 else 0.0
        alpha_cust = monthly_cust / (current_monthly_spend ** beta) if monthly_cust > 0 else 0.0
        alpha_conv = monthly_conv / (current_monthly_spend ** beta) if monthly_conv > 0 else 0.0

        curves[str(channel)] = {
            "channel": str(channel),
            "current_monthly_spend": round(current_monthly_spend, 2),
            "historical_roas": safe_div(rev_total, spend_total),
            "historical_cac": safe_div(spend_total, cust_total if cust_total > 0 else None),
            "beta": round(beta, 3),
            "alpha_revenue": alpha_rev,
            "alpha_customers": alpha_cust,
            "alpha_conversions": alpha_conv,
            "uncertainty_pct": round(uncertainty * 100.0, 1),
            "observations": int(len(daily)),
        }

    return curves


def _evaluate_allocation(alloc: Dict[str, float], curves: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    total_spend = sum(max(0.0, v) for v in alloc.values())
    exp_rev = 0.0
    exp_cust = 0.0
    exp_conv = 0.0
    weighted_unc = 0.0

    for ch, s in alloc.items():
        if ch not in curves or s <= 0:
            continue
        c = curves[ch]
        b = c["beta"]
        exp_rev += c["alpha_revenue"] * (s ** b)
        exp_cust += c["alpha_customers"] * (s ** b)
        exp_conv += c["alpha_conversions"] * (s ** b)
        weighted_unc += s * (c["uncertainty_pct"] / 100.0)

    unc_frac = (weighted_unc / total_spend) if total_spend > 0 else 0.18
    return {
        "total_spend": round(total_spend, 2),
        "expected_revenue": round(exp_rev, 2),
        "expected_customers": round(exp_cust, 1),
        "expected_conversions": round(exp_conv, 1),
        "expected_cac": safe_div(total_spend, exp_cust if exp_cust > 0 else None),
        "expected_roas": safe_div(exp_rev, total_spend),
        "revenue_range_low": round(exp_rev * (1.0 - unc_frac), 2),
        "revenue_range_high": round(exp_rev * (1.0 + unc_frac), 2),
        "uncertainty_pct": round(unc_frac * 100.0, 1),
    }


def optimize_budget(
    df: pd.DataFrame,
    total_budget: float,
    objective: str = "revenue",
    selected_channels: Optional[List[str]] = None,
    constraints_input: Optional[List[Dict[str, Any]]] = None,
    manual_allocations: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """
    Constrained nonlinear optimization (SLSQP) over concave diminishing-returns curves.
    Maximizes expected revenue, customers, or conversions subject to min/max channel
    bounds and total budget constraint.
    """
    curves = _fit_channel_curves(df)
    if not curves:
        return {
            "error": "No valid channel spend data available for optimization.",
            "channel_allocations": [],
        }

    channels = [c for c in (selected_channels or list(curves.keys())) if c in curves]
    if not channels:
        channels = list(curves.keys())

    # Override current spend if supplied
    constraint_map = {c["channel"]: c for c in (constraints_input or [])}
    current_alloc: Dict[str, float] = {}
    for ch in channels:
        ci = constraint_map.get(ch, {})
        current_alloc[ch] = float(ci.get("current_spend") if ci.get("current_spend") is not None else curves[ch]["current_monthly_spend"])

    # Normalize current plan display to exact historical monthly spend
    current_metrics = _evaluate_allocation(current_alloc, curves)

    # Bounds per channel (default: 0.35x to 2.0x of historical share scaled to budget)
    cur_total = max(1.0, sum(current_alloc.values()))
    bounds = []
    min_sum = 0.0
    max_sum = 0.0
    for ch in channels:
        ci = constraint_map.get(ch, {})
        scaled_share = (current_alloc[ch] / cur_total) * total_budget
        default_min = max(0.0, round(scaled_share * 0.25, 2))
        default_max = round(min(total_budget * 0.55, max(scaled_share * 2.4, total_budget * 0.20)), 2)
        lo = float(ci["min_spend"]) if ci.get("min_spend") is not None else default_min
        hi = float(ci["max_spend"]) if ci.get("max_spend") is not None else default_max
        lo = max(0.0, min(lo, total_budget))
        hi = max(lo, min(hi, total_budget))
        bounds.append((lo, hi))
        min_sum += lo
        max_sum += hi

    assumptions = [
        "Models diminishing marginal returns per channel using concave power-law curves fitted from historical spend and outcomes.",
        "Elasticity parameters are shrunk toward 0.76 to prevent overfitting on noisy or short time series.",
        "Results represent modeled estimates with uncertainty intervals, not guaranteed future performance.",
    ]

    # Relax bounds gracefully if user constraints are infeasible
    if min_sum > total_budget:
        scale = total_budget / min_sum
        bounds = [(lo * scale, max(lo * scale, hi)) for lo, hi in bounds]
        assumptions.append("Minimum spend constraints exceeded total budget and were proportionally scaled to remain feasible.")
    if max_sum < total_budget:
        scale = total_budget / max(1.0, max_sum)
        bounds = [(lo, hi * scale) for lo, hi in bounds]
        assumptions.append("Maximum spend constraints summed below total budget and were relaxed proportionally to remain feasible.")

    alpha_key = {
        "revenue": "alpha_revenue",
        "customers": "alpha_customers",
        "conversions": "alpha_conversions",
    }.get(objective, "alpha_revenue")

    # Ensure objective has signal; otherwise fall back to revenue
    if all(curves[ch][alpha_key] <= 0 for ch in channels):
        alpha_key = "alpha_revenue"
        assumptions.append(f"Selected objective '{objective}' had zero historical volume; optimized for revenue instead.")

    def neg_objective(x: np.ndarray) -> float:
        val = 0.0
        for i, ch in enumerate(channels):
            s = max(1e-6, float(x[i]))
            c = curves[ch]
            val += c[alpha_key] * (s ** c["beta"])
        return -val

    # Initial feasible point: proportional to current spend
    x0 = np.array([
        np.clip((current_alloc[ch] / cur_total) * total_budget, bounds[i][0], bounds[i][1])
        for i, ch in enumerate(channels)
    ], dtype=float)

    eq_constraint = {"type": "eq", "fun": lambda x: float(np.sum(x) - total_budget)}
    res = minimize(
        neg_objective,
        x0,
        method="SLSQP",
        bounds=bounds,
        constraints=[eq_constraint],
        options={"maxiter": 400, "ftol": 1e-8},
    )

    if res.success and np.all(np.isfinite(res.x)):
        opt_x = np.maximum(0.0, res.x)
        # Re-normalize tiny floating error
        if opt_x.sum() > 0:
            opt_x = opt_x * (total_budget / opt_x.sum())
    else:
        opt_x = x0 * (total_budget / max(1e-6, x0.sum()))
        assumptions.append("Optimizer converged to a feasible fallback allocation due to tight constraints.")

    recommended_alloc = {channels[i]: round(float(opt_x[i]), 2) for i in range(len(channels))}
    recommended_metrics = _evaluate_allocation(recommended_alloc, curves)

    # Optional manual simulation plan
    manual_metrics = None
    if manual_allocations:
        filtered_manual = {ch: max(0.0, float(manual_allocations.get(ch, 0.0))) for ch in channels}
        manual_metrics = _evaluate_allocation(filtered_manual, curves)

    # Build per-channel comparison table
    channel_rows = []
    for i, ch in enumerate(channels):
        c = curves[ch]
        cur_s = current_alloc[ch]
        rec_s = recommended_alloc[ch]
        b = c["beta"]
        cur_rev = c["alpha_revenue"] * (max(0.0, cur_s) ** b)
        rec_rev = c["alpha_revenue"] * (max(0.0, rec_s) ** b)
        cur_cust = c["alpha_customers"] * (max(0.0, cur_s) ** b)
        rec_cust = c["alpha_customers"] * (max(0.0, rec_s) ** b)
        delta_s = rec_s - cur_s
        delta_pct = safe_div(delta_s, cur_s, 100.0) if cur_s > 0 else None

        channel_rows.append(
            {
                "channel": ch,
                "current_spend": round(cur_s, 2),
                "recommended_spend": round(rec_s, 2),
                "min_spend": round(bounds[i][0], 2),
                "max_spend": round(bounds[i][1], 2),
                "spend_delta": round(delta_s, 2),
                "spend_delta_pct": round(delta_pct, 1) if delta_pct is not None else None,
                "recommended_share_pct": round((rec_s / total_budget) * 100.0, 1) if total_budget > 0 else 0.0,
                "current_expected_revenue": round(cur_rev, 2),
                "recommended_expected_revenue": round(rec_rev, 2),
                "current_expected_customers": round(cur_cust, 1),
                "recommended_expected_customers": round(rec_cust, 1),
                "elasticity_beta": c["beta"],
                "uncertainty_pct": c["uncertainty_pct"],
                "historical_roas": c["historical_roas"],
                "historical_cac": c["historical_cac"],
            }
        )

    channel_rows.sort(key=lambda r: r["recommended_spend"], reverse=True)

    return {
        "objective": objective,
        "total_budget": round(total_budget, 2),
        "current_plan": current_metrics,
        "recommended_plan": recommended_metrics,
        "manual_plan": manual_metrics,
        "channel_allocations": channel_rows,
        "lift_vs_current": {
            "revenue_delta": round(recommended_metrics["expected_revenue"] - current_metrics["expected_revenue"], 2),
            "revenue_delta_pct": safe_div(
                recommended_metrics["expected_revenue"] - current_metrics["expected_revenue"],
                current_metrics["expected_revenue"],
                100.0,
            ),
            "customers_delta": round(recommended_metrics["expected_customers"] - current_metrics["expected_customers"], 1),
            "roas_delta": (
                round(recommended_metrics["expected_roas"] - current_metrics["expected_roas"], 2)
                if recommended_metrics["expected_roas"] is not None and current_metrics["expected_roas"] is not None
                else None
            ),
            "cac_delta": (
                round(recommended_metrics["expected_cac"] - current_metrics["expected_cac"], 2)
                if recommended_metrics["expected_cac"] is not None and current_metrics["expected_cac"] is not None
                else None
            ),
        },
        "assumptions": assumptions,
    }
