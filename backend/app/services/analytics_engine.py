from datetime import date, timedelta
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from app.models.db_models import CampaignRecord, UploadedDataset
from app.services.data_pipeline import safe_div


def load_campaign_df(
    db: Session,
    workspace_id: str,
    dataset_id: Optional[str] = None,
    date_start: Optional[date] = None,
    date_end: Optional[date] = None,
    channel: Optional[str] = None,
) -> pd.DataFrame:
    q = db.query(CampaignRecord).filter(CampaignRecord.workspace_id == workspace_id)
    if dataset_id:
        q = q.filter(CampaignRecord.dataset_id == dataset_id)
    else:
        latest = (
            db.query(UploadedDataset)
            .filter(UploadedDataset.workspace_id == workspace_id, UploadedDataset.status == "processed")
            .order_by(UploadedDataset.created_at.desc())
            .first()
        )
        if not latest:
            return pd.DataFrame()
        q = q.filter(CampaignRecord.dataset_id == latest.id)

    if date_start:
        q = q.filter(CampaignRecord.date >= date_start)
    if date_end:
        q = q.filter(CampaignRecord.date <= date_end)
    if channel:
        q = q.filter(CampaignRecord.channel == channel)

    rows = q.all()
    if not rows:
        return pd.DataFrame()

    data = [
        {
            "id": r.id,
            "date": r.date,
            "campaign_name": r.campaign_name,
            "channel": r.channel,
            "campaign_objective": r.campaign_objective,
            "impressions": r.impressions,
            "clicks": r.clicks,
            "leads": r.leads,
            "conversions": r.conversions,
            "spend": float(r.spend or 0.0),
            "revenue": float(r.revenue or 0.0),
            "customers_acquired": r.customers_acquired,
            "average_order_value": r.average_order_value,
            "cogs": r.cogs,
        }
        for r in rows
    ]
    return pd.DataFrame(data)


def _aggregate_metrics(df: pd.DataFrame) -> Dict[str, Any]:
    if df.empty:
        return {
            "total_spend": 0.0,
            "total_revenue": 0.0,
            "total_impressions": None,
            "total_clicks": None,
            "total_leads": None,
            "total_conversions": None,
            "total_customers": None,
            "cac": None,
            "roas": None,
            "ctr": None,
            "cpc": None,
            "cpl": None,
            "conversion_rate": None,
            "revenue_per_customer": None,
            "profit_value": 0.0,
            "profit_label": "Simplified Contribution Estimate (Revenue − Ad Spend)",
            "record_count": 0,
        }

    spend = float(df["spend"].sum())
    revenue = float(df["revenue"].sum())
    impr = float(df["impressions"].dropna().sum()) if df["impressions"].notna().any() else None
    clicks = float(df["clicks"].dropna().sum()) if df["clicks"].notna().any() else None
    leads = float(df["leads"].dropna().sum()) if df["leads"].notna().any() else None
    convs = float(df["conversions"].dropna().sum()) if df["conversions"].notna().any() else None
    customers = float(df["customers_acquired"].dropna().sum()) if df["customers_acquired"].notna().any() else None

    has_cogs = df["cogs"].notna().any()
    if has_cogs:
        cogs_total = float(df["cogs"].fillna(0.0).sum())
        profit_value = round(revenue - cogs_total - spend, 2)
        profit_label = "Contribution Profit (Revenue − COGS − Ad Spend)"
    else:
        profit_value = round(revenue - spend, 2)
        profit_label = "Simplified Contribution Estimate (Revenue − Ad Spend)"

    return {
        "total_spend": round(spend, 2),
        "total_revenue": round(revenue, 2),
        "total_impressions": round(impr, 0) if impr is not None else None,
        "total_clicks": round(clicks, 0) if clicks is not None else None,
        "total_leads": round(leads, 0) if leads is not None else None,
        "total_conversions": round(convs, 0) if convs is not None else None,
        "total_customers": round(customers, 0) if customers is not None else None,
        "cac": safe_div(spend, customers),
        "roas": safe_div(revenue, spend),
        "ctr": safe_div(clicks, impr, 100.0),
        "cpc": safe_div(spend, clicks),
        "cpl": safe_div(spend, leads),
        "conversion_rate": safe_div(convs, clicks, 100.0),
        "revenue_per_customer": safe_div(revenue, customers),
        "profit_value": profit_value,
        "profit_label": profit_label,
        "record_count": int(len(df)),
    }


def compute_channel_breakdown(df: pd.DataFrame) -> List[Dict[str, Any]]:
    if df.empty:
        return []
    total_spend = float(df["spend"].sum())
    total_rev = float(df["revenue"].sum())
    results = []
    for channel, grp in df.groupby("channel"):
        m = _aggregate_metrics(grp)
        m["channel"] = str(channel)
        m["spend_share_pct"] = safe_div(m["total_spend"], total_spend, 100.0) or 0.0
        m["revenue_share_pct"] = safe_div(m["total_revenue"], total_rev, 100.0) or 0.0
        m["campaign_count"] = int(grp["campaign_name"].nunique())
        results.append(m)
    results.sort(key=lambda x: x["total_revenue"], reverse=True)
    return results


def compute_campaign_breakdown(df: pd.DataFrame) -> List[Dict[str, Any]]:
    if df.empty:
        return []
    results = []
    for (camp, channel), grp in df.groupby(["campaign_name", "channel"]):
        m = _aggregate_metrics(grp)
        m["campaign_name"] = str(camp)
        m["channel"] = str(channel)
        objectives = grp["campaign_objective"].dropna().unique().tolist()
        m["campaign_objective"] = objectives[0] if objectives else None
        m["date_start"] = str(grp["date"].min())
        m["date_end"] = str(grp["date"].max())
        m["days_active"] = int(grp["date"].nunique())

        # Trend: compare second half vs first half ROAS
        grp_sorted = grp.sort_values("date")
        if len(grp_sorted) >= 6:
            mid = len(grp_sorted) // 2
            first_half = grp_sorted.iloc[:mid]
            second_half = grp_sorted.iloc[mid:]
            roas_1 = safe_div(float(first_half["revenue"].sum()), float(first_half["spend"].sum()))
            roas_2 = safe_div(float(second_half["revenue"].sum()), float(second_half["spend"].sum()))
            if roas_1 and roas_1 > 0 and roas_2 is not None:
                m["roas_trend_pct"] = round(((roas_2 - roas_1) / roas_1) * 100.0, 2)
            else:
                m["roas_trend_pct"] = None
        else:
            m["roas_trend_pct"] = None

        # Status classification
        roas = m["roas"]
        if roas is None:
            m["status"] = "insufficient_data"
        elif roas < 1.0:
            m["status"] = "losing_money"
        elif roas < 2.0:
            m["status"] = "underperforming"
        elif roas >= 3.5:
            m["status"] = "top_performer"
        else:
            m["status"] = "healthy"

        results.append(m)
    results.sort(key=lambda x: (x["roas"] if x["roas"] is not None else -1), reverse=True)
    return results


def compute_trends(df: pd.DataFrame, granularity: str = "weekly") -> List[Dict[str, Any]]:
    if df.empty:
        return []
    work = df.copy()
    work["dt"] = pd.to_datetime(work["date"])
    if granularity == "daily":
        work["bucket"] = work["dt"].dt.strftime("%Y-%m-%d")
    elif granularity == "monthly":
        work["bucket"] = work["dt"].dt.to_period("M").astype(str)
    else:
        work["bucket"] = work["dt"].dt.to_period("W").apply(lambda p: p.start_time.strftime("%Y-%m-%d"))

    series = []
    for bucket, grp in work.groupby("bucket"):
        m = _aggregate_metrics(grp)
        series.append(
            {
                "period": bucket,
                "spend": m["total_spend"],
                "revenue": m["total_revenue"],
                "customers": m["total_customers"],
                "conversions": m["total_conversions"],
                "leads": m["total_leads"],
                "clicks": m["total_clicks"],
                "impressions": m["total_impressions"],
                "cac": m["cac"],
                "roas": m["roas"],
                "conversion_rate": m["conversion_rate"],
            }
        )
    series.sort(key=lambda x: x["period"])
    return series


def compute_insights(df: pd.DataFrame, channels: List[Dict[str, Any]], campaigns: List[Dict[str, Any]]) -> Dict[str, Any]:
    if df.empty:
        return {
            "best_channel_by_revenue": None,
            "best_channel_by_roas": None,
            "most_expensive_channel_cac": None,
            "losing_campaigns": [],
            "high_spend_low_conversion": [],
            "declining_campaigns": [],
            "anomalies": [],
            "highlights": [],
        }

    best_rev = max(channels, key=lambda c: c["total_revenue"]) if channels else None
    channels_with_roas = [c for c in channels if c["roas"] is not None]
    best_roas = max(channels_with_roas, key=lambda c: c["roas"]) if channels_with_roas else None
    channels_with_cac = [c for c in channels if c["cac"] is not None]
    worst_cac = max(channels_with_cac, key=lambda c: c["cac"]) if channels_with_cac else None

    losing = [c for c in campaigns if c["roas"] is not None and c["roas"] < 1.0]

    spend_median = float(np.median([c["total_spend"] for c in campaigns])) if campaigns else 0.0
    conv_rates = [c["conversion_rate"] for c in campaigns if c["conversion_rate"] is not None]
    cr_median = float(np.median(conv_rates)) if conv_rates else 0.0
    high_spend_low_conv = [
        c for c in campaigns
        if c["total_spend"] >= spend_median
        and c["conversion_rate"] is not None
        and c["conversion_rate"] < cr_median * 0.75
    ]

    declining = [
        c for c in campaigns
        if c["roas_trend_pct"] is not None and c["roas_trend_pct"] <= -10.0
    ]

    # Simple z-score anomaly detection on daily total spend and ROAS
    anomalies = []
    daily = df.groupby("date").agg(spend=("spend", "sum"), revenue=("revenue", "sum")).reset_index()
    if len(daily) >= 10:
        daily["roas"] = daily.apply(lambda r: safe_div(r["revenue"], r["spend"]), axis=1)
        spend_mean = float(daily["spend"].mean())
        spend_std = float(daily["spend"].std())
        if spend_std > 0:
            for _, row in daily.iterrows():
                z = (float(row["spend"]) - spend_mean) / spend_std
                if abs(z) >= 2.5:
                    anomalies.append(
                        {
                            "date": str(row["date"]),
                            "metric": "daily_spend",
                            "value": round(float(row["spend"]), 2),
                            "z_score": round(z, 2),
                            "description": f"Daily spend was {'unusually high' if z > 0 else 'unusually low'} ({z:+.1f}σ vs average).",
                        }
                    )
    anomalies = anomalies[-8:]

    highlights = []
    if best_rev:
        highlights.append(
            f"{best_rev['channel']} drives the highest revenue at {best_rev['total_revenue']:,.2f} ({best_rev['revenue_share_pct']:.1f}% of total)."
        )
    if best_roas:
        highlights.append(
            f"{best_roas['channel']} achieves the strongest ROAS at {best_roas['roas']:.2f}x."
        )
    if worst_cac:
        highlights.append(
            f"{worst_cac['channel']} has the highest CAC at {worst_cac['cac']:,.2f} per acquired customer."
        )
    if losing:
        wasted = sum(c["total_spend"] for c in losing)
        highlights.append(
            f"{len(losing)} campaign(s) are operating below 1.0x ROAS, representing {wasted:,.2f} in spend."
        )
    if declining:
        highlights.append(
            f"{len(declining)} campaign(s) show a ROAS decline of 10%+ in the second half of the period."
        )

    return {
        "best_channel_by_revenue": best_rev["channel"] if best_rev else None,
        "best_channel_by_roas": best_roas["channel"] if best_roas else None,
        "most_expensive_channel_cac": worst_cac["channel"] if worst_cac else None,
        "losing_campaigns": losing[:10],
        "high_spend_low_conversion": high_spend_low_conv[:10],
        "declining_campaigns": declining[:10],
        "anomalies": anomalies,
        "highlights": highlights,
    }


def compute_overview(df: pd.DataFrame, granularity: str = "weekly") -> Dict[str, Any]:
    metrics = _aggregate_metrics(df)
    channels = compute_channel_breakdown(df)
    campaigns = compute_campaign_breakdown(df)
    trends = compute_trends(df, granularity=granularity)
    insights = compute_insights(df, channels, campaigns)

    date_start = str(df["date"].min()) if not df.empty else None
    date_end = str(df["date"].max()) if not df.empty else None

    return {
        "date_start": date_start,
        "date_end": date_end,
        "metrics": metrics,
        "channels": channels,
        "campaigns": campaigns,
        "trends": trends,
        "insights": insights,
    }


def compare_date_ranges(
    df: pd.DataFrame,
    period_a_start: date,
    period_a_end: date,
    period_b_start: date,
    period_b_end: date,
) -> Dict[str, Any]:
    dfa = df[(df["date"] >= period_a_start) & (df["date"] <= period_a_end)]
    dfb = df[(df["date"] >= period_b_start) & (df["date"] <= period_b_end)]
    ma = _aggregate_metrics(dfa)
    mb = _aggregate_metrics(dfb)

    deltas = {}
    for k in ["total_spend", "total_revenue", "total_customers", "total_conversions", "cac", "roas", "conversion_rate"]:
        va, vb = ma.get(k), mb.get(k)
        if va is not None and vb is not None and va != 0:
            deltas[k] = round(((vb - va) / abs(va)) * 100.0, 2)
        else:
            deltas[k] = None

    return {
        "period_a": {"start": str(period_a_start), "end": str(period_a_end), "metrics": ma},
        "period_b": {"start": str(period_b_start), "end": str(period_b_end), "metrics": mb},
        "pct_change_b_vs_a": deltas,
    }
