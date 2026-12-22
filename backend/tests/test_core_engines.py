import pandas as pd
import pytest

from app.services.analytics_engine import (
    compute_campaign_breakdown,
    compute_channel_breakdown,
    compute_overview,
)
from app.services.data_pipeline import (
    detect_schema,
    generate_synthetic_demo_csv,
    normalize_channel_name,
    process_dataframe,
    safe_div,
    validate_dataframe,
)
from app.services.forecasting import train_and_forecast
from app.services.optimizer import optimize_budget


def test_channel_normalization_and_safe_div():
    assert normalize_channel_name("fb ads") == "Meta Ads"
    assert normalize_channel_name("Google_Ads") == "Google Ads"
    assert normalize_channel_name("linkedin") == "LinkedIn Ads"
    assert safe_div(100, 0) is None
    assert safe_div(100, None) is None
    assert safe_div(50, 200, 100.0) == 25.0


def test_schema_detection_and_validation_catches_issues():
    df = pd.DataFrame({
        "Day": ["2026-01-01", "not-a-date", "2026-01-02", "2026-01-03", "2026-01-03"],
        "Campaign": ["Alpha", "Alpha", "Gamma", "Beta", "Beta"],
        "Source": ["fb", "Facebook Ads", "Meta", "google ads", "google ads"],
        "Ad Spend": ["$100", "50", "-20", "200", "200"],
        "Sales": ["300", "50", "80", "600", "600"],
        "New Customers": ["3", "1", "1", "6", "6"],
    })
    mapping, profiles = detect_schema(df)
    assert mapping["Day"] == "date"
    assert mapping["Campaign"] == "campaign_name"
    assert mapping["Source"] == "channel"
    assert mapping["Ad Spend"] == "spend"
    assert mapping["Sales"] == "revenue"
    assert mapping["New Customers"] == "customers_acquired"

    report = validate_dataframe(df, mapping)
    assert report["is_valid"] is True
    assert report["invalid_date_count"] == 1
    assert report["negative_counts"]["spend"] == 1
    assert report["duplicate_count"] == 1
    assert "fb" in report["channel_normalization_preview"]

    cleaned, meta = process_dataframe(df, mapping, drop_duplicates=True, drop_negative_rows=True)
    assert len(cleaned) == 2
    assert meta["invalid_dates_dropped"] == 1
    assert meta["negative_rows_dropped"] == 1
    assert meta["duplicates_dropped"] == 1


def test_zero_denominator_and_analytics_aggregation():
    df = pd.DataFrame({
        "date": pd.to_datetime(["2026-01-01", "2026-01-02"]).date,
        "campaign_name": ["ZeroClicks", "Healthy"],
        "channel": ["Meta Ads", "Google Ads"],
        "campaign_objective": ["Conversions", "Conversions"],
        "impressions": [1000.0, 2000.0],
        "clicks": [0.0, 100.0],
        "leads": [0.0, 10.0],
        "conversions": [0.0, 5.0],
        "spend": [0.0, 200.0],
        "revenue": [0.0, 800.0],
        "customers_acquired": [0.0, 4.0],
        "average_order_value": [None, 200.0],
        "cogs": [None, None],
    })
    ov = compute_overview(df)
    assert ov["metrics"]["total_spend"] == 200.0
    assert ov["metrics"]["total_revenue"] == 800.0
    assert ov["metrics"]["roas"] == 4.0
    assert ov["metrics"]["cac"] == 50.0
    assert "Simplified Contribution Estimate" in ov["metrics"]["profit_label"]

    channels = compute_channel_breakdown(df)
    meta = next(c for c in channels if c["channel"] == "Meta Ads")
    assert meta["roas"] is None
    assert meta["cac"] is None
    assert meta["cpc"] is None

    camps = compute_campaign_breakdown(df)
    assert len(camps) == 2


def test_forecasting_pipeline_and_small_data_fallback(tmp_path):
    # Small dataset -> baseline fallback
    small_df = pd.DataFrame({
        "date": pd.date_range("2026-01-01", periods=10, freq="D").date,
        "campaign_name": ["C1"] * 10,
        "channel": ["Google Ads"] * 10,
        "impressions": [1000.0] * 10,
        "clicks": [50.0] * 10,
        "leads": [5.0] * 10,
        "conversions": [3.0] * 10,
        "spend": [100.0] * 10,
        "revenue": [350.0] * 10,
        "customers_acquired": [3.0] * 10,
    })
    fb = train_and_forecast(small_df, "ws_test", "ds_small", "revenue", horizon_days=14)
    assert fb["status"] == "baseline_fallback"
    assert len(fb["forecast_points"]) == 14
    assert len(fb["limitations"]) >= 1

    # Full synthetic dataset -> trained ML model with chronological split
    csv_path = str(tmp_path / "demo.csv")
    generate_synthetic_demo_csv(csv_path, days=90, seed=7)
    raw = pd.read_csv(csv_path)
    mapping, _ = detect_schema(raw)
    cleaned, _ = process_dataframe(raw, mapping)
    res = train_and_forecast(cleaned, "ws_test", "ds_full", "revenue", horizon_days=30)
    assert res["status"] == "completed"
    assert res["metrics"]["rmse"] is not None
    assert len(res["model_comparison"]) >= 3
    assert len(res["forecast_points"]) == 30
    assert res["train_end"] < res["test_start"]


def test_budget_optimizer_constraints(tmp_path):
    csv_path = str(tmp_path / "opt_demo.csv")
    generate_synthetic_demo_csv(csv_path, days=60, seed=11)
    raw = pd.read_csv(csv_path)
    mapping, _ = detect_schema(raw)
    cleaned, _ = process_dataframe(raw, mapping)

    opt = optimize_budget(
        cleaned,
        total_budget=50000.0,
        objective="revenue",
        constraints_input=[
            {"channel": "Google Ads", "min_spend": 10000.0, "max_spend": 25000.0},
            {"channel": "Meta Ads", "min_spend": 8000.0, "max_spend": 20000.0},
        ],
    )
    assert opt["recommended_plan"]["total_spend"] == pytest.approx(50000.0, abs=1.0)
    g = next(a for a in opt["channel_allocations"] if a["channel"] == "Google Ads")
    assert 9999.0 <= g["recommended_spend"] <= 25001.0
