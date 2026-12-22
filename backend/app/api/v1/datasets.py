import os
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import List, Optional

import pandas as pd
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import assert_workspace_access, get_current_user
from app.models.db_models import (
    AnalyticsSnapshot,
    AuditLog,
    CampaignRecord,
    ChannelPerformance,
    DatasetColumn,
    UploadedDataset,
    User,
)
from app.schemas.api_schemas import DatasetOut, DatasetProcessRequest, DatasetValidateRequest
from app.services.analytics_engine import (
    compute_campaign_breakdown,
    compute_channel_breakdown,
    compute_overview,
)
from app.services.data_pipeline import (
    detect_schema,
    generate_synthetic_demo_csv,
    process_dataframe,
    read_csv_dataframe,
    validate_dataframe,
)

router = APIRouter(prefix="/datasets", tags=["Datasets"])


def _safe_filename(name: str) -> str:
    base = os.path.basename(name or "upload.csv")
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "_", base)
    return cleaned[:120] or "upload.csv"


def _persist_processed_dataset(
    db: Session,
    ds: UploadedDataset,
    processed_df: pd.DataFrame,
    meta: dict,
    user_id: str,
) -> None:
    # Remove any prior processed records for this dataset (re-processing idempotency)
    db.query(CampaignRecord).filter(CampaignRecord.dataset_id == ds.id).delete()
    db.query(ChannelPerformance).filter(ChannelPerformance.dataset_id == ds.id).delete()
    db.query(AnalyticsSnapshot).filter(AnalyticsSnapshot.dataset_id == ds.id).delete()

    records = []
    for _, row in processed_df.iterrows():
        def _opt(val):
            return None if pd.isna(val) else float(val)

        records.append(
            CampaignRecord(
                workspace_id=ds.workspace_id,
                dataset_id=ds.id,
                date=row["date"],
                campaign_name=str(row["campaign_name"]),
                channel=str(row["channel"]),
                campaign_objective=row["campaign_objective"] if pd.notna(row["campaign_objective"]) else None,
                impressions=_opt(row["impressions"]),
                clicks=_opt(row["clicks"]),
                leads=_opt(row["leads"]),
                conversions=_opt(row["conversions"]),
                spend=float(row["spend"]),
                revenue=float(row["revenue"]),
                customers_acquired=_opt(row["customers_acquired"]),
                average_order_value=_opt(row["average_order_value"]),
                cogs=_opt(row["cogs"]),
                ctr=_opt(row["ctr"]),
                cpc=_opt(row["cpc"]),
                cpl=_opt(row["cpl"]),
                conversion_rate=_opt(row["conversion_rate"]),
                cac=_opt(row["cac"]),
                roas=_opt(row["roas"]),
                contribution_estimate=_opt(row["contribution_estimate"]),
            )
        )
    db.bulk_save_objects(records)

    # Compute and store channel performance & analytics snapshot
    overview = compute_overview(processed_df)
    channels = overview["channels"]
    d_start = processed_df["date"].min() if len(processed_df) > 0 else None
    d_end = processed_df["date"].max() if len(processed_df) > 0 else None

    for ch in channels:
        db.add(
            ChannelPerformance(
                workspace_id=ds.workspace_id,
                dataset_id=ds.id,
                channel=ch["channel"],
                period_start=d_start,
                period_end=d_end,
                total_spend=ch["total_spend"],
                total_revenue=ch["total_revenue"],
                total_impressions=ch["total_impressions"],
                total_clicks=ch["total_clicks"],
                total_leads=ch["total_leads"],
                total_conversions=ch["total_conversions"],
                total_customers=ch["total_customers"],
                cac=ch["cac"],
                roas=ch["roas"],
                ctr=ch["ctr"],
                cpc=ch["cpc"],
                cpl=ch["cpl"],
                conversion_rate=ch["conversion_rate"],
                revenue_per_customer=ch["revenue_per_customer"],
            )
        )

    db.add(
        AnalyticsSnapshot(
            workspace_id=ds.workspace_id,
            dataset_id=ds.id,
            period_start=d_start,
            period_end=d_end,
            overview_metrics=overview["metrics"],
            channel_breakdown=channels,
            campaign_rankings=overview["campaigns"][:25],
            insights=overview["insights"],
        )
    )

    ds.processed_row_count = int(len(processed_df))
    ds.status = "processed"
    ds.processing_metadata = meta
    ds.date_start = d_start
    ds.date_end = d_end
    db.add(
        AuditLog(
            workspace_id=ds.workspace_id,
            user_id=user_id,
            action="dataset.process",
            resource_type="dataset",
            resource_id=ds.id,
            details={"processed_rows": ds.processed_row_count},
        )
    )


@router.post("/upload", response_model=DatasetOut, status_code=status.HTTP_201_CREATED)
async def upload_dataset(
    workspace_id: str = Form(...),
    name: Optional[str] = Form(default=None),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_workspace_access(db, current_user.id, workspace_id)
    settings = get_settings()

    orig_name = _safe_filename(file.filename or "campaign_data.csv")
    if not orig_name.lower().endswith(".csv"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only CSV files (.csv) are supported.",
        )

    raw_bytes = await file.read()
    if len(raw_bytes) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")
    if len(raw_bytes) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
        )

    ds_id = str(uuid.uuid4())
    ws_dir = Path(settings.UPLOAD_STORAGE_DIR) / workspace_id
    ws_dir.mkdir(parents=True, exist_ok=True)
    storage_path = str(ws_dir / f"{ds_id}_{orig_name}")

    with open(storage_path, "wb") as f:
        f.write(raw_bytes)

    try:
        df = read_csv_dataframe(storage_path)
    except Exception as exc:
        Path(storage_path).unlink(missing_ok=True)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid CSV format: {exc}")

    suggested_mapping, column_profiles = detect_schema(df)
    validation = validate_dataframe(df, suggested_mapping)

    ds = UploadedDataset(
        id=ds_id,
        workspace_id=workspace_id,
        uploaded_by=current_user.id,
        name=(name or Path(orig_name).stem).strip()[:255],
        original_filename=orig_name,
        storage_path=storage_path,
        file_size_bytes=len(raw_bytes),
        row_count=int(len(df)),
        processed_row_count=0,
        status="validated" if validation["is_valid"] else "uploaded",
        is_demo=False,
        column_mapping=suggested_mapping,
        validation_report=validation,
    )
    db.add(ds)
    db.flush()

    for prof in column_profiles:
        db.add(DatasetColumn(dataset_id=ds.id, **prof))

    db.add(
        AuditLog(
            workspace_id=workspace_id,
            user_id=current_user.id,
            action="dataset.upload",
            resource_type="dataset",
            resource_id=ds.id,
            details={"filename": orig_name, "rows": len(df)},
        )
    )
    db.commit()
    db.refresh(ds)
    return DatasetOut.model_validate(ds)


@router.post("/demo", response_model=DatasetOut, status_code=status.HTTP_201_CREATED)
def load_demo_dataset(
    workspace_id: str = Query(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generate a realistic synthetic CSV and run it through the exact same validation & processing pipeline."""
    assert_workspace_access(db, current_user.id, workspace_id)
    settings = get_settings()

    ds_id = str(uuid.uuid4())
    ws_dir = Path(settings.UPLOAD_STORAGE_DIR) / workspace_id
    ws_dir.mkdir(parents=True, exist_ok=True)
    storage_path = str(ws_dir / f"{ds_id}_synthetic_demo_campaigns.csv")

    generate_synthetic_demo_csv(storage_path, days=180, seed=42)
    file_size = Path(storage_path).stat().st_size
    df = read_csv_dataframe(storage_path)

    suggested_mapping, column_profiles = detect_schema(df)
    validation = validate_dataframe(df, suggested_mapping)
    processed_df, meta = process_dataframe(df, suggested_mapping)
    meta["is_synthetic_demo"] = True

    ds = UploadedDataset(
        id=ds_id,
        workspace_id=workspace_id,
        uploaded_by=current_user.id,
        name="Synthetic Demo Dataset (180 Days)",
        original_filename="synthetic_demo_campaigns.csv",
        storage_path=storage_path,
        file_size_bytes=file_size,
        row_count=int(len(df)),
        processed_row_count=int(len(processed_df)),
        status="uploaded",
        is_demo=True,
        column_mapping=suggested_mapping,
        validation_report=validation,
    )
    db.add(ds)
    db.flush()

    for prof in column_profiles:
        db.add(DatasetColumn(dataset_id=ds.id, **prof))

    _persist_processed_dataset(db, ds, processed_df, meta, current_user.id)
    db.commit()
    db.refresh(ds)
    return DatasetOut.model_validate(ds)


@router.get("", response_model=List[DatasetOut])
def list_datasets(
    workspace_id: str = Query(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_workspace_access(db, current_user.id, workspace_id)
    datasets = (
        db.query(UploadedDataset)
        .filter(UploadedDataset.workspace_id == workspace_id)
        .order_by(UploadedDataset.created_at.desc())
        .all()
    )
    return [DatasetOut.model_validate(d) for d in datasets]


@router.get("/{dataset_id}", response_model=DatasetOut)
def get_dataset(
    dataset_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ds = db.query(UploadedDataset).filter(UploadedDataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found")
    assert_workspace_access(db, current_user.id, ds.workspace_id)
    return DatasetOut.model_validate(ds)


@router.post("/{dataset_id}/validate", response_model=DatasetOut)
def validate_dataset(
    dataset_id: str,
    payload: DatasetValidateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ds = db.query(UploadedDataset).filter(UploadedDataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found")
    assert_workspace_access(db, current_user.id, ds.workspace_id)

    df = read_csv_dataframe(ds.storage_path)
    mapping = payload.column_mapping if payload.column_mapping is not None else (ds.column_mapping or {})
    validation = validate_dataframe(df, mapping)

    ds.column_mapping = mapping
    ds.validation_report = validation
    if ds.status != "processed":
        ds.status = "validated" if validation["is_valid"] else "uploaded"

    # Update mapped_field on DatasetColumn rows
    for col_row in ds.columns:
        col_row.mapped_field = mapping.get(col_row.source_name)

    db.commit()
    db.refresh(ds)
    return DatasetOut.model_validate(ds)


@router.post("/{dataset_id}/process", response_model=DatasetOut)
def process_dataset(
    dataset_id: str,
    payload: DatasetProcessRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ds = db.query(UploadedDataset).filter(UploadedDataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found")
    assert_workspace_access(db, current_user.id, ds.workspace_id)

    df = read_csv_dataframe(ds.storage_path)
    mapping = payload.column_mapping if payload.column_mapping is not None else (ds.column_mapping or {})
    validation = validate_dataframe(df, mapping)
    if not validation["is_valid"]:
        ds.column_mapping = mapping
        ds.validation_report = validation
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": "Dataset failed required schema validation. Please map required columns.",
                "validation_report": validation,
            },
        )

    processed_df, meta = process_dataframe(
        df,
        mapping,
        drop_duplicates=payload.drop_duplicates,
        drop_negative_rows=payload.drop_negative_rows,
    )
    if len(processed_df) == 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No valid rows remained after cleaning invalid dates/spend/negative rows.",
        )

    ds.column_mapping = mapping
    ds.validation_report = validation
    for col_row in ds.columns:
        col_row.mapped_field = mapping.get(col_row.source_name)

    _persist_processed_dataset(db, ds, processed_df, meta, current_user.id)
    db.commit()
    db.refresh(ds)
    return DatasetOut.model_validate(ds)
