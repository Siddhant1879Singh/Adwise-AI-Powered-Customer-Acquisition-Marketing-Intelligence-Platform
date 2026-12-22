import math
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from app.core.config import get_settings

try:
    from xgboost import XGBRegressor
    HAS_XGBOOST = True
except Exception:
    HAS_XGBOOST = False

MIN_DAILY_ROWS_FOR_ML = 28
MIN_CHANNEL_ROWS_FOR_ML = 40
MODEL_VERSION = "1.0.0"


def _compute_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, Optional[float]]:
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(math.sqrt(mean_squared_error(y_true, y_pred)))

    # MAPE only when mathematically appropriate (all |y_true| >= 1.0)
    mape: Optional[float] = None
    mape_note = "Excluded because some actual values are zero or near-zero."
    mask = np.abs(y_true) >= 1.0
    if len(y_true) > 0 and mask.all():
        mape = float(np.mean(np.abs((y_true[mask] - y_pred[mask]) / y_true[mask])) * 100.0)
        mape = round(mape, 2)
        mape_note = "Computed over test period where all actuals >= 1."
    elif len(y_true) > 0 and mask.sum() >= max(3, int(0.8 * len(y_true))):
        mape = float(np.mean(np.abs((y_true[mask] - y_pred[mask]) / y_true[mask])) * 100.0)
        mape = round(mape, 2)
        mape_note = f"Computed over {int(mask.sum())}/{len(y_true)} non-zero test observations."

    return {
        "mae": round(mae, 3),
        "rmse": round(rmse, 3),
        "mape": mape,
        "mape_note": mape_note,
    }


def _prepare_daily_panel(df: pd.DataFrame, target: str) -> pd.DataFrame:
    """Aggregate records to daily totals with temporal & historical lag features."""
    work = df.copy()
    work["dt"] = pd.to_datetime(work["date"])
    agg_dict: Dict[str, Any] = {
        "spend": "sum",
        "revenue": "sum",
        "impressions": "sum",
        "clicks": "sum",
        "leads": "sum",
        "conversions": "sum",
        "customers_acquired": "sum",
    }
    daily = work.groupby("dt").agg(agg_dict).sort_index().reset_index()

    # Check if target actually exists in raw data
    if target not in work.columns or work[target].dropna().empty:
        daily[target] = np.nan
        return daily

    daily["day_of_week"] = daily["dt"].dt.day_of_week
    daily["day_of_month"] = daily["dt"].dt.day
    daily["month"] = daily["dt"].dt.month
    daily["is_weekend"] = (daily["day_of_week"] >= 5).astype(int)
    daily["trend_idx"] = np.arange(len(daily), dtype=float)
    daily["sin_week"] = np.sin(2 * np.pi * daily["day_of_week"] / 7.0)
    daily["cos_week"] = np.cos(2 * np.pi * daily["day_of_week"] / 7.0)

    # Lag features (strictly causal — no data leakage)
    daily["lag_1"] = daily[target].shift(1)
    daily["lag_7"] = daily[target].shift(7)
    daily["rolling_7_mean"] = daily[target].shift(1).rolling(7, min_periods=1).mean()
    daily["spend_rolling_7"] = daily["spend"].shift(1).rolling(7, min_periods=1).mean()
    daily["ctr"] = np.where(daily["impressions"] > 0, daily["clicks"] / daily["impressions"], 0.0)
    daily["cvr"] = np.where(daily["clicks"] > 0, daily["conversions"] / daily["clicks"], 0.0)

    return daily


def _try_log_mlflow(target: str, model_name: str, metrics: Dict[str, Any], params: Dict[str, Any]) -> Optional[str]:
    settings = get_settings()
    if not settings.MLFLOW_ENABLED:
        return None
    try:
        import mlflow
        mlflow.set_tracking_uri(settings.MLFLOW_TRACKING_URI)
        mlflow.set_experiment(f"adwise-{target}")
        with mlflow.start_run(run_name=model_name) as run:
            mlflow.log_params(params)
            for k, v in metrics.items():
                if isinstance(v, (int, float)):
                    mlflow.log_metric(k, float(v))
            return run.info.run_id
    except Exception:
        return None


def _build_future_forecast(
    daily: pd.DataFrame,
    target: str,
    model_obj: Any,
    feature_cols: List[str],
    residual_std: float,
    horizon_days: int,
    planned_daily_spend: Optional[float] = None,
) -> List[Dict[str, Any]]:
    last_date = daily["dt"].max()
    recent_window = daily.tail(14)
    avg_spend = float(recent_window["spend"].mean()) if planned_daily_spend is None else float(planned_daily_spend)
    avg_impr_per_spend = (
        float(recent_window["impressions"].sum() / max(1.0, recent_window["spend"].sum()))
        if recent_window["impressions"].sum() > 0 else 0.0
    )
    avg_clicks_per_spend = (
        float(recent_window["clicks"].sum() / max(1.0, recent_window["spend"].sum()))
        if recent_window["clicks"].sum() > 0 else 0.0
    )
    avg_leads_per_spend = (
        float(recent_window["leads"].sum() / max(1.0, recent_window["spend"].sum()))
        if recent_window["leads"].sum() > 0 else 0.0
    )
    avg_convs_per_spend = (
        float(recent_window["conversions"].sum() / max(1.0, recent_window["spend"].sum()))
        if recent_window["conversions"].sum() > 0 else 0.0
    )
    avg_ctr = float(recent_window["ctr"].mean()) if "ctr" in recent_window else 0.0
    avg_cvr = float(recent_window["cvr"].mean()) if "cvr" in recent_window else 0.0

    history_targets = daily[target].tolist()
    history_spends = daily["spend"].tolist()
    trend_start = float(daily["trend_idx"].max()) + 1.0

    points = []
    for step in range(1, horizon_days + 1):
        fut_dt = last_date + timedelta(days=step)
        dow = fut_dt.weekday()
        is_wknd = 1 if dow >= 5 else 0
        # Reflect typical weekday/weekend spend rhythm subtly when using historical avg spend
        spend_est = avg_spend * (0.88 if is_wknd else 1.05) if planned_daily_spend is None else avg_spend

        lag_1 = history_targets[-1] if history_targets else 0.0
        lag_7 = history_targets[-7] if len(history_targets) >= 7 else lag_1
        roll_7 = float(np.mean(history_targets[-7:])) if history_targets else 0.0
        spend_roll_7 = float(np.mean(history_spends[-7:])) if history_spends else spend_est

        row = {
            "spend": spend_est,
            "impressions": spend_est * avg_impr_per_spend,
            "clicks": spend_est * avg_clicks_per_spend,
            "leads": spend_est * avg_leads_per_spend,
            "conversions": spend_est * avg_convs_per_spend,
            "day_of_week": dow,
            "day_of_month": fut_dt.day,
            "month": fut_dt.month,
            "is_weekend": is_wknd,
            "trend_idx": trend_start + (step - 1),
            "sin_week": math.sin(2 * math.pi * dow / 7.0),
            "cos_week": math.cos(2 * math.pi * dow / 7.0),
            "lag_1": lag_1,
            "lag_7": lag_7,
            "rolling_7_mean": roll_7,
            "spend_rolling_7": spend_roll_7,
            "ctr": avg_ctr,
            "cvr": avg_cvr,
        }
        X_fut = pd.DataFrame([{c: row[c] for c in feature_cols}])
        pred = float(max(0.0, model_obj.predict(X_fut)[0]))

        # Uncertainty grows slightly with horizon
        interval_half = 1.96 * residual_std * math.sqrt(1.0 + 0.025 * step)
        lower = max(0.0, pred - interval_half)
        upper = pred + interval_half

        history_targets.append(pred)
        history_spends.append(spend_est)

        points.append(
            {
                "date": fut_dt.strftime("%Y-%m-%d"),
                "predicted": round(pred, 2),
                "lower_bound": round(lower, 2),
                "upper_bound": round(upper, 2),
                "assumed_spend": round(spend_est, 2),
            }
        )
    return points


def train_and_forecast(
    df: pd.DataFrame,
    workspace_id: str,
    dataset_id: str,
    target: str,
    horizon_days: int = 30,
) -> Dict[str, Any]:
    """
    Train forecasting models using chronological split, compare against baseline,
    persist artifact with Joblib, and return forecast payload.
    """
    assert target in ("customers_acquired", "revenue"), f"Unsupported target: {target}"
    daily = _prepare_daily_panel(df, target)
    limitations: List[str] = []

    if daily.empty or daily[target].isna().all():
        return {
            "target": target,
            "model_name": "Unavailable",
            "model_version": MODEL_VERSION,
            "status": "insufficient_data",
            "artifact_path": None,
            "train_start": None,
            "train_end": None,
            "test_start": None,
            "test_end": None,
            "sample_count": 0,
            "metrics": {"mae": None, "rmse": None, "mape": None, "mape_note": "Target column missing."},
            "model_comparison": [],
            "limitations": [f"The uploaded dataset does not contain '{target}' values. Cannot train a forecasting model."],
            "mlflow_run_id": None,
            "actual_vs_predicted": [],
            "forecast_points": [],
            "summary": {"horizon_days": horizon_days, "total_predicted": None, "avg_daily_predicted": None},
        }

    n_days = len(daily)
    # Insufficient data fallback: clearly labeled baseline estimate
    if n_days < MIN_DAILY_ROWS_FOR_ML:
        recent_ratio = float(daily[target].sum() / max(1.0, daily["spend"].sum()))
        avg_daily = float(daily[target].mean())
        std_daily = float(daily[target].std()) if n_days > 1 else avg_daily * 0.25
        avg_spend = float(daily["spend"].mean())
        last_dt = daily["dt"].max()
        limitations.append(
            f"Only {n_days} day(s) of history available (minimum {MIN_DAILY_ROWS_FOR_ML} required for ML training). "
            "Showing a clearly labelled historical average baseline estimate instead of a trained ML model."
        )
        points = []
        for s in range(1, horizon_days + 1):
            fut_dt = last_dt + timedelta(days=s)
            points.append(
                {
                    "date": fut_dt.strftime("%Y-%m-%d"),
                    "predicted": round(max(0.0, avg_daily), 2),
                    "lower_bound": round(max(0.0, avg_daily - 1.96 * std_daily), 2),
                    "upper_bound": round(max(0.0, avg_daily + 1.96 * std_daily), 2),
                    "assumed_spend": round(avg_spend, 2),
                }
            )
        return {
            "target": target,
            "model_name": "Historical Average Baseline (Insufficient Data)",
            "model_version": MODEL_VERSION,
            "status": "baseline_fallback",
            "artifact_path": None,
            "train_start": daily["dt"].min().date(),
            "train_end": daily["dt"].max().date(),
            "test_start": None,
            "test_end": None,
            "sample_count": n_days,
            "metrics": {
                "mae": None,
                "rmse": None,
                "mape": None,
                "mape_note": "Too few observations for chronological holdout evaluation.",
                "historical_target_per_spend": round(recent_ratio, 4),
            },
            "model_comparison": [],
            "limitations": limitations,
            "mlflow_run_id": None,
            "actual_vs_predicted": [
                {"date": row["dt"].strftime("%Y-%m-%d"), "actual": round(float(row[target]), 2), "predicted": round(avg_daily, 2), "split": "history"}
                for _, row in daily.iterrows()
            ],
            "forecast_points": points,
            "summary": {
                "horizon_days": horizon_days,
                "total_predicted": round(sum(p["predicted"] for p in points), 2),
                "total_lower": round(sum(p["lower_bound"] for p in points), 2),
                "total_upper": round(sum(p["upper_bound"] for p in points), 2),
                "avg_daily_predicted": round(avg_daily, 2),
                "assumed_total_spend": round(sum(p["assumed_spend"] for p in points), 2),
            },
        }

    # Drop initial rows with NaN lags
    model_df = daily.dropna(subset=["lag_1", "lag_7", target]).reset_index(drop=True)
    feature_cols = [
        "spend",
        "day_of_week",
        "day_of_month",
        "month",
        "is_weekend",
        "trend_idx",
        "sin_week",
        "cos_week",
        "lag_1",
        "lag_7",
        "rolling_7_mean",
        "spend_rolling_7",
        "ctr",
        "cvr",
    ]
    # Add spend-correlated operational columns if present and non-zero
    for extra in ["impressions", "clicks", "leads", "conversions"]:
        if extra in model_df.columns and model_df[extra].sum() > 0:
            feature_cols.append(extra)

    # Chronological 80/20 split (strictly no shuffling!)
    split_idx = max(14, int(len(model_df) * 0.8))
    train_df = model_df.iloc[:split_idx]
    test_df = model_df.iloc[split_idx:]
    if len(test_df) < 5:
        split_idx = len(model_df) - 5
        train_df = model_df.iloc[:split_idx]
        test_df = model_df.iloc[split_idx:]

    X_train = train_df[feature_cols]
    y_train = train_df[target].values.astype(float)
    X_test = test_df[feature_cols]
    y_test = test_df[target].values.astype(float)

    candidates: Dict[str, Any] = {
        "Baseline (Ridge Regression)": Pipeline([("scaler", StandardScaler()), ("model", Ridge(alpha=10.0))]),
        "Random Forest": RandomForestRegressor(n_estimators=120, max_depth=8, random_state=42, n_jobs=-1),
        "Gradient Boosting": GradientBoostingRegressor(n_estimators=120, max_depth=3, learning_rate=0.06, random_state=42),
    }
    if HAS_XGBOOST:
        candidates["XGBoost"] = XGBRegressor(
            n_estimators=120,
            max_depth=3,
            learning_rate=0.06,
            subsample=0.85,
            colsample_bytree=0.85,
            random_state=42,
            verbosity=0,
        )

    comparison = []
    best_name = None
    best_rmse = float("inf")
    best_preds = None
    best_model = None

    for name, est in candidates.items():
        est.fit(X_train, y_train)
        preds = np.maximum(0.0, est.predict(X_test))
        m = _compute_metrics(y_test, preds)
        comparison.append({"model_name": name, **m})
        if m["rmse"] is not None and m["rmse"] < best_rmse:
            best_rmse = m["rmse"]
            best_name = name
            best_preds = preds
            best_model = est

    # Compute residual std on test set for prediction intervals
    residuals = y_test - best_preds
    residual_std = float(np.std(residuals)) if len(residuals) > 1 else float(best_rmse)
    residual_std = max(residual_std, 0.05 * float(np.mean(y_test)) if np.mean(y_test) > 0 else 1.0)

    # Compare vs Baseline explicitly
    baseline_entry = next((c for c in comparison if c["model_name"].startswith("Baseline")), None)
    best_entry = next((c for c in comparison if c["model_name"] == best_name), comparison[0])
    improvement_vs_baseline_pct = None
    if baseline_entry and baseline_entry["rmse"] and baseline_entry["rmse"] > 0:
        improvement_vs_baseline_pct = round(
            ((baseline_entry["rmse"] - best_entry["rmse"]) / baseline_entry["rmse"]) * 100.0, 2
        )

    # Actual vs predicted series (test set + last 21 train points for chart context)
    train_preds = np.maximum(0.0, best_model.predict(X_train))
    actual_vs_pred = []
    tail_start = max(0, len(train_df) - 21)
    for i in range(tail_start, len(train_df)):
        actual_vs_pred.append(
            {
                "date": train_df.iloc[i]["dt"].strftime("%Y-%m-%d"),
                "actual": round(float(y_train[i]), 2),
                "predicted": round(float(train_preds[i]), 2),
                "split": "train",
            }
        )
    for i in range(len(test_df)):
        actual_vs_pred.append(
            {
                "date": test_df.iloc[i]["dt"].strftime("%Y-%m-%d"),
                "actual": round(float(y_test[i]), 2),
                "predicted": round(float(best_preds[i]), 2),
                "split": "test",
            }
        )

    # Refit winning model on all available history for forward forecast
    best_model.fit(model_df[feature_cols], model_df[target].values.astype(float))
    forecast_points = _build_future_forecast(
        daily=model_df,
        target=target,
        model_obj=best_model,
        feature_cols=feature_cols,
        residual_std=residual_std,
        horizon_days=horizon_days,
    )

    # Persist model artifact with Joblib
    settings = get_settings()
    model_dir = Path(settings.MODEL_STORAGE_DIR) / workspace_id
    model_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    artifact_path = str(model_dir / f"{target}_{dataset_id[:8]}_{ts}.joblib")
    joblib.dump(
        {
            "model": best_model,
            "model_name": best_name,
            "feature_cols": feature_cols,
            "residual_std": residual_std,
            "target": target,
            "model_version": MODEL_VERSION,
        },
        artifact_path,
    )

    if len(model_df) < 90:
        limitations.append(
            f"Model trained on {len(model_df)} daily observations. Longer histories (90–365+ days) improve seasonal accuracy."
        )
    limitations.append(
        "Forecasts assume future spend follows recent weekday/weekend patterns unless overridden via scenario prediction."
    )
    limitations.append(
        "Predictions represent statistical estimates with 95% residual-based intervals, not guaranteed outcomes."
    )

    mlflow_run_id = _try_log_mlflow(
        target=target,
        model_name=best_name,
        metrics={"mae": best_entry["mae"], "rmse": best_entry["rmse"], "mape": best_entry["mape"] or -1.0},
        params={"dataset_id": dataset_id, "sample_count": len(model_df), "horizon_days": horizon_days},
    )

    summary = {
        "horizon_days": horizon_days,
        "total_predicted": round(sum(p["predicted"] for p in forecast_points), 2),
        "total_lower": round(sum(p["lower_bound"] for p in forecast_points), 2),
        "total_upper": round(sum(p["upper_bound"] for p in forecast_points), 2),
        "avg_daily_predicted": round(float(np.mean([p["predicted"] for p in forecast_points])), 2),
        "assumed_total_spend": round(sum(p["assumed_spend"] for p in forecast_points), 2),
        "improvement_vs_baseline_pct": improvement_vs_baseline_pct,
    }

    return {
        "target": target,
        "model_name": best_name,
        "model_version": MODEL_VERSION,
        "status": "completed",
        "artifact_path": artifact_path,
        "train_start": train_df["dt"].min().date(),
        "train_end": train_df["dt"].max().date(),
        "test_start": test_df["dt"].min().date(),
        "test_end": test_df["dt"].max().date(),
        "sample_count": int(len(model_df)),
        "metrics": {**best_entry, "improvement_vs_baseline_pct": improvement_vs_baseline_pct},
        "model_comparison": comparison,
        "limitations": limitations,
        "mlflow_run_id": mlflow_run_id,
        "actual_vs_predicted": actual_vs_pred,
        "forecast_points": forecast_points,
        "summary": summary,
    }


def predict_with_spend_scenario(
    df: pd.DataFrame,
    artifact_path: Optional[str],
    target: str,
    planned_spend: float,
    horizon_days: int = 30,
    channel: Optional[str] = None,
) -> Dict[str, Any]:
    """Run a spend-conditioned prediction using persisted model or diminishing-returns baseline."""
    scoped_df = df[df["channel"] == channel] if channel else df
    if scoped_df.empty:
        return {"error": "No historical data found for the selected scope."}

    daily_spend = planned_spend / max(1, horizon_days)
    if artifact_path and Path(artifact_path).exists() and not channel:
        bundle = joblib.load(artifact_path)
        daily = _prepare_daily_panel(scoped_df, target).dropna(subset=["lag_1", "lag_7", target]).reset_index(drop=True)
        if not daily.empty:
            points = _build_future_forecast(
                daily=daily,
                target=target,
                model_obj=bundle["model"],
                feature_cols=bundle["feature_cols"],
                residual_std=bundle["residual_std"],
                horizon_days=horizon_days,
                planned_daily_spend=daily_spend,
            )
            return {
                "target": target,
                "method": bundle["model_name"],
                "channel": channel or "All Channels",
                "planned_spend": round(planned_spend, 2),
                "horizon_days": horizon_days,
                "predicted_total": round(sum(p["predicted"] for p in points), 2),
                "lower_bound": round(sum(p["lower_bound"] for p in points), 2),
                "upper_bound": round(sum(p["upper_bound"] for p in points), 2),
                "note": "Generated using persisted ML model with spend scenario override.",
            }

    # Diminishing-returns baseline estimate for channel-scoped or unmodeled scenarios
    total_hist_spend = float(scoped_df["spend"].sum())
    total_hist_target = float(scoped_df[target].dropna().sum()) if target in scoped_df.columns else 0.0
    days_hist = max(1, int(scoped_df["date"].nunique()))
    avg_period_spend = total_hist_spend * (horizon_days / days_hist)
    base_eff = total_hist_target / max(1.0, total_hist_spend)
    scale_ratio = planned_spend / max(1.0, avg_period_spend)
    # Concave diminishing returns exponent 0.78
    pred_total = max(0.0, (avg_period_spend * base_eff) * (scale_ratio ** 0.78))
    return {
        "target": target,
        "method": "Diminishing-Returns Historical Baseline",
        "channel": channel or "All Channels",
        "planned_spend": round(planned_spend, 2),
        "horizon_days": horizon_days,
        "predicted_total": round(pred_total, 2),
        "lower_bound": round(pred_total * 0.80, 2),
        "upper_bound": round(pred_total * 1.20, 2),
        "note": "Estimate applies a concave diminishing-returns curve (elasticity 0.78) to historical efficiency. Not a guaranteed outcome.",
    }
