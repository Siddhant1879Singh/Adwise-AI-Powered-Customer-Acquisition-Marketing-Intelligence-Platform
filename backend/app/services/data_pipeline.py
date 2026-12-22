import csv
import io
import math
import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

STANDARD_FIELDS = [
    "date",
    "campaign_name",
    "channel",
    "impressions",
    "clicks",
    "leads",
    "conversions",
    "spend",
    "revenue",
    "customers_acquired",
    "average_order_value",
    "campaign_objective",
    "cogs",
]

REQUIRED_FIELDS = ["date", "campaign_name", "channel", "spend"]

NUMERIC_FIELDS = {
    "impressions",
    "clicks",
    "leads",
    "conversions",
    "spend",
    "revenue",
    "customers_acquired",
    "average_order_value",
    "cogs",
}

FIELD_ALIASES: Dict[str, List[str]] = {
    "date": ["date", "day", "report_date", "campaign_date", "week", "month", "period", "timestamp"],
    "campaign_name": ["campaign_name", "campaign", "ad_campaign", "campaign_title", "name", "initiative"],
    "channel": ["channel", "marketing_channel", "source", "platform", "network", "medium", "ad_platform", "traffic_source"],
    "impressions": ["impressions", "impr", "views", "ad_impressions", "reach"],
    "clicks": ["clicks", "link_clicks", "ad_clicks", "total_clicks"],
    "leads": ["leads", "mqls", "signups", "inquiries", "total_leads", "lead_count"],
    "conversions": ["conversions", "conv", "purchases", "orders", "total_conversions", "actions"],
    "spend": ["spend", "ad_spend", "advertising_spend", "cost", "media_spend", "budget_spent", "amount_spent", "marketing_spend"],
    "revenue": ["revenue", "sales", "attributed_revenue", "total_revenue", "gross_revenue", "income", "conversion_value"],
    "customers_acquired": ["customers_acquired", "customers", "new_customers", "acquisitions", "acquired_customers", "buyers"],
    "average_order_value": ["average_order_value", "aov", "avg_order_value", "order_value"],
    "campaign_objective": ["campaign_objective", "objective", "goal", "campaign_goal", "funnel_stage"],
    "cogs": ["cogs", "cost_of_goods_sold", "product_cost", "variable_cost"],
}

CHANNEL_NORMALIZATION: Dict[str, str] = {
    "google": "Google Ads",
    "google ads": "Google Ads",
    "google_ads": "Google Ads",
    "googlead": "Google Ads",
    "adwords": "Google Ads",
    "gads": "Google Ads",
    "sem": "Google Ads",
    "search": "Google Ads",
    "paid search": "Google Ads",
    "fb": "Meta Ads",
    "facebook": "Meta Ads",
    "facebook ads": "Meta Ads",
    "fb ads": "Meta Ads",
    "meta": "Meta Ads",
    "meta ads": "Meta Ads",
    "instagram": "Meta Ads",
    "instagram ads": "Meta Ads",
    "ig ads": "Meta Ads",
    "linkedin": "LinkedIn Ads",
    "linkedin ads": "LinkedIn Ads",
    "li ads": "LinkedIn Ads",
    "youtube": "YouTube Ads",
    "youtube ads": "YouTube Ads",
    "yt ads": "YouTube Ads",
    "tiktok": "TikTok Ads",
    "tiktok ads": "TikTok Ads",
    "tt ads": "TikTok Ads",
    "email": "Email Marketing",
    "email marketing": "Email Marketing",
    "newsletter": "Email Marketing",
    "edm": "Email Marketing",
    "seo": "Organic Search",
    "organic": "Organic Search",
    "organic search": "Organic Search",
    "affiliate": "Affiliate",
    "affiliates": "Affiliate",
    "partner": "Affiliate",
    "influencer": "Influencer Marketing",
    "influencer marketing": "Influencer Marketing",
    "creator": "Influencer Marketing",
    "display": "Display Ads",
    "display ads": "Display Ads",
    "programmatic": "Display Ads",
    "twitter": "X Ads",
    "x": "X Ads",
    "x ads": "X Ads",
    "bing": "Microsoft Ads",
    "bing ads": "Microsoft Ads",
    "microsoft ads": "Microsoft Ads",
}


def _normalize_header(col: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "_", col.strip().lower()).strip("_")
    return cleaned


def normalize_channel_name(raw: Any) -> str:
    if raw is None or (isinstance(raw, float) and math.isnan(raw)):
        return "Unknown"
    text = str(raw).strip()
    if not text:
        return "Unknown"
    key = re.sub(r"\s+", " ", text.lower()).strip()
    if key in CHANNEL_NORMALIZATION:
        return CHANNEL_NORMALIZATION[key]
    key_underscore = key.replace("_", " ").replace("-", " ")
    if key_underscore in CHANNEL_NORMALIZATION:
        return CHANNEL_NORMALIZATION[key_underscore]
    return text.title()


def clean_numeric_series(series: pd.Series) -> pd.Series:
    """Parse numeric values safely stripping currency symbols, commas, and whitespace."""
    if pd.api.types.is_numeric_dtype(series):
        return pd.to_numeric(series, errors="coerce")
    cleaned = (
        series.astype(str)
        .str.strip()
        .replace({"": np.nan, "nan": np.nan, "None": np.nan, "null": np.nan, "N/A": np.nan, "-": np.nan})
        .str.replace(r"[$₹€£,\s%]", "", regex=True)
    )
    return pd.to_numeric(cleaned, errors="coerce")


def safe_div(numerator: Optional[float], denominator: Optional[float], scale: float = 1.0) -> Optional[float]:
    if numerator is None or denominator is None:
        return None
    if isinstance(numerator, float) and (math.isnan(numerator) or math.isinf(numerator)):
        return None
    if isinstance(denominator, float) and (math.isnan(denominator) or math.isinf(denominator)):
        return None
    if denominator == 0:
        return None
    val = (float(numerator) / float(denominator)) * scale
    if math.isnan(val) or math.isinf(val):
        return None
    return round(val, 4)


def read_csv_dataframe(file_path: str) -> pd.DataFrame:
    encodings = ["utf-8-sig", "utf-8", "latin-1"]
    last_err = None
    for enc in encodings:
        try:
            df = pd.read_csv(file_path, encoding=enc)
            df.columns = [str(c).strip() for c in df.columns]
            return df
        except Exception as exc:
            last_err = exc
    raise ValueError(f"Could not parse CSV file: {last_err}")


def detect_schema(df: pd.DataFrame) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """Detect column types and suggest mapping from CSV column names to standard fields."""
    mapping: Dict[str, str] = {}
    used_targets: set[str] = set()
    column_profiles: List[Dict[str, Any]] = []

    for col in df.columns:
        norm = _normalize_header(col)
        series = df[col]
        null_count = int(series.isna().sum())
        unique_count = int(series.nunique(dropna=True))
        samples = [
            (None if (isinstance(v, float) and math.isnan(v)) else str(v)[:80])
            for v in series.dropna().head(4).tolist()
        ]

        # Type detection
        detected_type = "string"
        non_null = series.dropna()
        if len(non_null) > 0:
            num_parsed = clean_numeric_series(non_null)
            if num_parsed.notna().mean() >= 0.8:
                detected_type = "number"
            else:
                dt_parsed = pd.to_datetime(non_null, errors="coerce", format="mixed")
                if dt_parsed.notna().mean() >= 0.8:
                    detected_type = "date"

        best_field: Optional[str] = None
        best_conf = 0.0
        for std_field, aliases in FIELD_ALIASES.items():
            if std_field in used_targets:
                continue
            if norm == std_field or norm in aliases:
                best_field = std_field
                best_conf = 0.98
                break
            for alias in aliases:
                if alias in norm or norm in alias:
                    conf = 0.72 if len(alias) >= 4 else 0.55
                    if conf > best_conf:
                        best_field = std_field
                        best_conf = conf

        if best_field:
            used_targets.add(best_field)
            mapping[col] = best_field

        column_profiles.append(
            {
                "source_name": col,
                "mapped_field": best_field,
                "detected_type": detected_type,
                "null_count": null_count,
                "unique_count": unique_count,
                "sample_values": samples,
                "confidence": round(best_conf, 2),
            }
        )

    return mapping, column_profiles


def validate_dataframe(df: pd.DataFrame, column_mapping: Dict[str, str]) -> Dict[str, Any]:
    """Validate uploaded CSV against mapped schema and return a structured report."""
    # Invert mapping: standard_field -> source_col
    field_to_col: Dict[str, str] = {}
    for src, std in column_mapping.items():
        if std in STANDARD_FIELDS and src in df.columns:
            field_to_col[std] = src

    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []

    if len(df) == 0:
        errors.append({"code": "EMPTY_FILE", "message": "Uploaded CSV contains no data rows."})

    missing_required = [f for f in REQUIRED_FIELDS if f not in field_to_col]
    if missing_required:
        errors.append(
            {
                "code": "MISSING_REQUIRED_COLUMNS",
                "message": f"Required fields are not mapped: {', '.join(missing_required)}",
                "fields": missing_required,
            }
        )

    missing_optional = [f for f in STANDARD_FIELDS if f not in field_to_col and f not in REQUIRED_FIELDS]
    if missing_optional:
        warnings.append(
            {
                "code": "MISSING_OPTIONAL_FIELDS",
                "message": f"Optional fields not present (handled gracefully): {', '.join(missing_optional)}",
                "fields": missing_optional,
            }
        )

    # Missing value counts per mapped column
    missing_values: Dict[str, int] = {}
    for std, src in field_to_col.items():
        n_null = int(df[src].isna().sum() + (df[src].astype(str).str.strip() == "").sum())
        if n_null > 0:
            missing_values[std] = n_null
            if std in REQUIRED_FIELDS:
                warnings.append(
                    {
                        "code": "MISSING_VALUES",
                        "field": std,
                        "count": n_null,
                        "message": f"Column '{src}' ({std}) has {n_null} missing value(s).",
                    }
                )

    # Invalid dates
    invalid_date_count = 0
    if "date" in field_to_col:
        src = field_to_col["date"]
        parsed = pd.to_datetime(df[src], errors="coerce", format="mixed")
        invalid_date_count = int(parsed.isna().sum())
        if invalid_date_count > 0:
            warnings.append(
                {
                    "code": "INVALID_DATES",
                    "field": "date",
                    "count": invalid_date_count,
                    "message": f"{invalid_date_count} row(s) contain invalid or unparseable dates and will be excluded during processing.",
                }
            )

    # Numeric validation and negative checks
    negative_counts: Dict[str, int] = {}
    invalid_numeric_counts: Dict[str, int] = {}
    for std in NUMERIC_FIELDS:
        if std not in field_to_col:
            continue
        src = field_to_col[std]
        raw_non_null = df[src].notna() & (df[src].astype(str).str.strip() != "")
        parsed = clean_numeric_series(df[src])
        bad_num = int((raw_non_null & parsed.isna()).sum())
        if bad_num > 0:
            invalid_numeric_counts[std] = bad_num
            warnings.append(
                {
                    "code": "INVALID_NUMERIC",
                    "field": std,
                    "count": bad_num,
                    "message": f"Column '{src}' ({std}) has {bad_num} non-numeric value(s).",
                }
            )
        neg_count = int((parsed < 0).sum())
        if neg_count > 0:
            negative_counts[std] = neg_count
            warnings.append(
                {
                    "code": "NEGATIVE_VALUES",
                    "field": std,
                    "count": neg_count,
                    "message": f"Column '{src}' ({std}) has {neg_count} negative value(s).",
                }
            )

    # Duplicate rows
    duplicate_count = int(df.duplicated().sum())
    if duplicate_count > 0:
        warnings.append(
            {
                "code": "DUPLICATE_ROWS",
                "count": duplicate_count,
                "message": f"Detected {duplicate_count} exact duplicate row(s).",
            }
        )

    # Inconsistent channel names
    channel_normalization_preview: Dict[str, str] = {}
    if "channel" in field_to_col:
        src = field_to_col["channel"]
        unique_raw = [str(x).strip() for x in df[src].dropna().unique().tolist() if str(x).strip()]
        norm_groups: Dict[str, List[str]] = {}
        for raw in unique_raw:
            norm = normalize_channel_name(raw)
            norm_groups.setdefault(norm, []).append(raw)
            if raw != norm:
                channel_normalization_preview[raw] = norm
        inconsistent = {k: v for k, v in norm_groups.items() if len(v) > 1}
        if inconsistent:
            warnings.append(
                {
                    "code": "INCONSISTENT_CHANNELS",
                    "details": inconsistent,
                    "message": f"Found inconsistent channel naming that will be standardized ({len(inconsistent)} group(s)).",
                }
            )

    total_issues = len(errors) + len(warnings)
    quality_score = max(0, min(100, 100 - len(errors) * 35 - sum(
        min(10, 2 + (w.get("count", 0) // 10)) for w in warnings if w.get("code") != "MISSING_OPTIONAL_FIELDS"
    )))

    return {
        "is_valid": len(errors) == 0,
        "row_count": int(len(df)),
        "column_count": int(len(df.columns)),
        "quality_score": quality_score,
        "errors": errors,
        "warnings": warnings,
        "missing_values": missing_values,
        "invalid_date_count": invalid_date_count,
        "invalid_numeric_counts": invalid_numeric_counts,
        "negative_counts": negative_counts,
        "duplicate_count": duplicate_count,
        "channel_normalization_preview": channel_normalization_preview,
        "mapped_fields": sorted(list(field_to_col.keys())),
        "total_issues": total_issues,
    }


def process_dataframe(
    df: pd.DataFrame,
    column_mapping: Dict[str, str],
    drop_duplicates: bool = True,
    drop_negative_rows: bool = True,
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Clean, normalize, and compute derived metrics for campaign records."""
    field_to_col = {std: src for src, std in column_mapping.items() if std in STANDARD_FIELDS and src in df.columns}
    missing_req = [f for f in REQUIRED_FIELDS if f not in field_to_col]
    if missing_req:
        raise ValueError(f"Missing required mapped columns: {', '.join(missing_req)}")

    original_rows = len(df)
    out = pd.DataFrame()

    out["date"] = pd.to_datetime(df[field_to_col["date"]], errors="coerce", format="mixed").dt.date
    out["campaign_name"] = df[field_to_col["campaign_name"]].astype(str).str.strip().replace({"": "Unnamed Campaign", "nan": "Unnamed Campaign"})
    out["channel_raw"] = df[field_to_col["channel"]].astype(str).str.strip()
    out["channel"] = out["channel_raw"].apply(normalize_channel_name)

    if "campaign_objective" in field_to_col:
        out["campaign_objective"] = df[field_to_col["campaign_objective"]].astype(str).str.strip().replace({"": None, "nan": None})
    else:
        out["campaign_objective"] = None

    for std in NUMERIC_FIELDS:
        if std in field_to_col:
            out[std] = clean_numeric_series(df[field_to_col[std]])
        else:
            out[std] = np.nan

    # Drop invalid dates
    invalid_dates_dropped = int(out["date"].isna().sum())
    out = out[out["date"].notna()].copy()

    # Fill required spend missing with 0? Better: drop rows with null spend if unparseable
    invalid_spend_dropped = int(out["spend"].isna().sum())
    out = out[out["spend"].notna()].copy()

    # If revenue missing, treat as 0 only for rows? Keep NaN->0 if revenue column wasn't present and flag it.
    revenue_present = "revenue" in field_to_col
    if not revenue_present:
        out["revenue"] = 0.0
    else:
        out["revenue"] = out["revenue"].fillna(0.0)

    # Negative rows handling
    neg_dropped = 0
    if drop_negative_rows:
        mask_neg = (out["spend"] < 0) | (out["revenue"] < 0)
        for nf in ["impressions", "clicks", "leads", "conversions", "customers_acquired"]:
            if nf in out.columns:
                mask_neg = mask_neg | (out[nf].fillna(0) < 0)
        neg_dropped = int(mask_neg.sum())
        out = out[~mask_neg].copy()

    # Duplicate handling
    dups_dropped = 0
    if drop_duplicates:
        before = len(out)
        out = out.drop_duplicates(subset=["date", "campaign_name", "channel", "spend", "revenue"]).copy()
        dups_dropped = before - len(out)

    # Do NOT silently fabricate customers_acquired if missing; preserve None so analytics reports availability.
    # If average_order_value missing and revenue & customers exist, derive it.
    out = out.sort_values("date").reset_index(drop=True)

    # Derived metrics row-level
    def _row_derived(row):
        impr = None if pd.isna(row["impressions"]) else float(row["impressions"])
        clicks = None if pd.isna(row["clicks"]) else float(row["clicks"])
        leads = None if pd.isna(row["leads"]) else float(row["leads"])
        convs = None if pd.isna(row["conversions"]) else float(row["conversions"])
        spend = float(row["spend"])
        rev = float(row["revenue"])
        cust = None if pd.isna(row["customers_acquired"]) else float(row["customers_acquired"])
        aov = None if pd.isna(row["average_order_value"]) else float(row["average_order_value"])
        cogs = None if pd.isna(row["cogs"]) else float(row["cogs"])

        if aov is None and cust is not None and cust > 0:
            aov = safe_div(rev, cust)

        contrib = (rev - cogs - spend) if cogs is not None else (rev - spend)

        return pd.Series(
            {
                "ctr": safe_div(clicks, impr, 100.0),
                "cpc": safe_div(spend, clicks),
                "cpl": safe_div(spend, leads),
                "conversion_rate": safe_div(convs, clicks, 100.0),
                "cac": safe_div(spend, cust),
                "roas": safe_div(rev, spend),
                "average_order_value": aov,
                "contribution_estimate": round(contrib, 2),
            }
        )

    if len(out) > 0:
        derived = out.apply(_row_derived, axis=1)
        for col in derived.columns:
            out[col] = derived[col]

    meta = {
        "original_row_count": original_rows,
        "processed_row_count": int(len(out)),
        "invalid_dates_dropped": invalid_dates_dropped,
        "invalid_spend_dropped": invalid_spend_dropped,
        "negative_rows_dropped": neg_dropped,
        "duplicates_dropped": dups_dropped,
        "has_revenue_column": revenue_present,
        "has_cogs_column": "cogs" in field_to_col,
        "has_customers_column": "customers_acquired" in field_to_col,
        "has_conversions_column": "conversions" in field_to_col,
        "has_leads_column": "leads" in field_to_col,
        "date_start": str(out["date"].min()) if len(out) > 0 else None,
        "date_end": str(out["date"].max()) if len(out) > 0 else None,
        "channels_normalized": sorted(out["channel"].unique().tolist()) if len(out) > 0 else [],
    }
    return out, meta


def generate_synthetic_demo_csv(output_path: str, days: int = 180, seed: int = 42) -> str:
    """Generate a realistic synthetic marketing dataset for demo exploration."""
    rng = np.random.default_rng(seed)
    end_date = date.today() - timedelta(days=1)
    start_date = end_date - timedelta(days=days - 1)

    channel_configs = [
        {
            "channel": "Google Ads",
            "campaigns": [
                ("Brand Search Exact", "Conversions", 1.0),
                ("Non-Brand High Intent", "Conversions", 0.85),
                ("Competitor Conquesting", "Traffic", 0.45),
            ],
            "daily_spend": (420, 780),
            "cpm": 22.0,
            "ctr": 0.048,
            "lead_rate": 0.14,
            "conv_rate": 0.055,
            "cust_ratio": 0.92,
            "aov": (135, 175),
        },
        {
            "channel": "Meta Ads",
            "campaigns": [
                ("Lookalike Prospecting", "Lead Generation", 0.72),
                ("Dynamic Retargeting", "Conversions", 1.18),
                ("Broad Video Awareness", "Awareness", 0.34),
            ],
            "daily_spend": (350, 690),
            "cpm": 13.5,
            "ctr": 0.021,
            "lead_rate": 0.11,
            "conv_rate": 0.032,
            "cust_ratio": 0.88,
            "aov": (110, 150),
        },
        {
            "channel": "LinkedIn Ads",
            "campaigns": [
                ("B2B Decision Makers", "Lead Generation", 0.95),
                ("Sponsored Thought Leadership", "Awareness", 0.58),
            ],
            "daily_spend": (260, 520),
            "cpm": 38.0,
            "ctr": 0.012,
            "lead_rate": 0.18,
            "conv_rate": 0.038,
            "cust_ratio": 0.85,
            "aov": (310, 420),
        },
        {
            "channel": "Email Marketing",
            "campaigns": [
                ("Lifecycle Winback", "Retention", 1.35),
                ("Weekly Product Digest", "Conversions", 1.05),
            ],
            "daily_spend": (60, 140),
            "cpm": 4.2,
            "ctr": 0.062,
            "lead_rate": 0.16,
            "conv_rate": 0.072,
            "cust_ratio": 0.95,
            "aov": (115, 155),
        },
        {
            "channel": "YouTube Ads",
            "campaigns": [
                ("In-Stream Product Demo", "Awareness", 0.60),
                ("Remarketing Shorts", "Conversions", 0.88),
            ],
            "daily_spend": (180, 360),
            "cpm": 10.8,
            "ctr": 0.014,
            "lead_rate": 0.08,
            "conv_rate": 0.022,
            "cust_ratio": 0.86,
            "aov": (125, 165),
        },
        {
            "channel": "TikTok Ads",
            "campaigns": [
                ("UGC Creator Hooks", "Lead Generation", 0.78),
                ("Spark Ads Retarget", "Conversions", 0.96),
            ],
            "daily_spend": (140, 320),
            "cpm": 8.9,
            "ctr": 0.025,
            "lead_rate": 0.09,
            "conv_rate": 0.026,
            "cust_ratio": 0.87,
            "aov": (92, 128),
        },
    ]

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "Date",
        "Campaign Name",
        "Channel",
        "Campaign Objective",
        "Impressions",
        "Clicks",
        "Leads",
        "Conversions",
        "Advertising Spend",
        "Revenue",
        "Customers Acquired",
        "Average Order Value",
    ]

    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for day_idx in range(days):
            curr = start_date + timedelta(days=day_idx)
            weekday_factor = 1.12 if curr.weekday() < 5 else 0.82
            seasonal_factor = 1.0 + 0.14 * math.sin(2 * math.pi * day_idx / 60.0)
            growth_trend = 1.0 + 0.18 * (day_idx / max(1, days - 1))

            for cfg in channel_configs:
                for camp_name, obj, efficiency in cfg["campaigns"]:
                    base_spend = rng.uniform(*cfg["daily_spend"]) * weekday_factor * seasonal_factor
                    # Diminishing returns curvature
                    spend = round(max(25.0, base_spend), 2)
                    diminish = (spend / 300.0) ** -0.14
                    noise = rng.normal(1.0, 0.12)
                    noise = max(0.65, min(1.45, noise))

                    # Introduce a realistic slight decline in Competitor Conquesting late in the window
                    if camp_name == "Competitor Conquesting" and day_idx > days * 0.7:
                        efficiency_adj = efficiency * 0.62
                    else:
                        efficiency_adj = efficiency

                    impressions = int(max(100, (spend / cfg["cpm"]) * 1000 * rng.normal(1.0, 0.08)))
                    clicks = int(max(1, impressions * cfg["ctr"] * noise))
                    leads = int(max(0, round(clicks * cfg["lead_rate"] * efficiency_adj * diminish * growth_trend)))
                    conversions = int(max(0, round(clicks * cfg["conv_rate"] * efficiency_adj * diminish * growth_trend)))
                    customers = int(max(0, round(conversions * cfg["cust_ratio"])))
                    aov = round(float(rng.uniform(*cfg["aov"])), 2)
                    revenue = round(customers * aov * max(0.85, min(1.18, rng.normal(1.0, 0.05))), 2)

                    writer.writerow(
                        {
                            "Date": curr.isoformat(),
                            "Campaign Name": camp_name,
                            "Channel": cfg["channel"],
                            "Campaign Objective": obj,
                            "Impressions": impressions,
                            "Clicks": clicks,
                            "Leads": leads,
                            "Conversions": conversions,
                            "Advertising Spend": spend,
                            "Revenue": revenue,
                            "Customers Acquired": customers,
                            "Average Order Value": aov,
                        }
                    )

    return output_path
