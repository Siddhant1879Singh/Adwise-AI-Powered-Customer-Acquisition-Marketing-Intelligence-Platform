from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import assert_workspace_access, get_current_user
from app.models.db_models import User
from app.services.analytics_engine import (
    compute_campaign_breakdown,
    compute_channel_breakdown,
    compute_overview,
    compute_trends,
    load_campaign_df,
)

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/overview")
def get_analytics_overview(
    workspace_id: str = Query(...),
    dataset_id: Optional[str] = Query(default=None),
    date_start: Optional[date] = Query(default=None),
    date_end: Optional[date] = Query(default=None),
    granularity: str = Query(default="weekly", pattern="^(daily|weekly|monthly)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ws = assert_workspace_access(db, current_user.id, workspace_id)
    df = load_campaign_df(db, workspace_id, dataset_id, date_start, date_end)
    overview = compute_overview(df, granularity=granularity)
    overview["currency"] = ws.currency
    return overview


@router.get("/campaigns")
def get_campaign_analytics(
    workspace_id: str = Query(...),
    dataset_id: Optional[str] = Query(default=None),
    date_start: Optional[date] = Query(default=None),
    date_end: Optional[date] = Query(default=None),
    channel: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    sort_by: str = Query(default="roas", pattern="^(roas|cac|total_revenue|total_spend|total_conversions|conversion_rate)$"),
    sort_dir: str = Query(default="desc", pattern="^(asc|desc)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ws = assert_workspace_access(db, current_user.id, workspace_id)
    df = load_campaign_df(db, workspace_id, dataset_id, date_start, date_end, channel=channel)
    campaigns = compute_campaign_breakdown(df)

    if search:
        q = search.strip().lower()
        campaigns = [c for c in campaigns if q in c["campaign_name"].lower() or q in c["channel"].lower()]

    reverse = sort_dir == "desc"
    campaigns.sort(
        key=lambda x: (x.get(sort_by) is not None, x.get(sort_by) if x.get(sort_by) is not None else 0.0),
        reverse=reverse,
    )

    total = len(campaigns)
    start = (page - 1) * page_size
    items = campaigns[start : start + page_size]
    return {
        "currency": ws.currency,
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": items,
    }


@router.get("/channels")
def get_channel_analytics(
    workspace_id: str = Query(...),
    dataset_id: Optional[str] = Query(default=None),
    date_start: Optional[date] = Query(default=None),
    date_end: Optional[date] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ws = assert_workspace_access(db, current_user.id, workspace_id)
    df = load_campaign_df(db, workspace_id, dataset_id, date_start, date_end)
    return {
        "currency": ws.currency,
        "channels": compute_channel_breakdown(df),
    }


@router.get("/trends")
def get_analytics_trends(
    workspace_id: str = Query(...),
    dataset_id: Optional[str] = Query(default=None),
    date_start: Optional[date] = Query(default=None),
    date_end: Optional[date] = Query(default=None),
    channel: Optional[str] = Query(default=None),
    granularity: str = Query(default="weekly", pattern="^(daily|weekly|monthly)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ws = assert_workspace_access(db, current_user.id, workspace_id)
    df = load_campaign_df(db, workspace_id, dataset_id, date_start, date_end, channel=channel)
    return {
        "currency": ws.currency,
        "granularity": granularity,
        "series": compute_trends(df, granularity=granularity),
    }
