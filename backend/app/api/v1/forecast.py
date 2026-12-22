from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import assert_workspace_access, get_current_user
from app.models.db_models import AuditLog, Forecast, ModelRun, UploadedDataset, User
from app.schemas.api_schemas import ForecastPredictRequest, ForecastTrainRequest
from app.services.analytics_engine import load_campaign_df
from app.services.forecasting import predict_with_spend_scenario, train_and_forecast

router = APIRouter(prefix="/forecast", tags=["Forecasting"])


def _resolve_dataset_id(db: Session, workspace_id: str, dataset_id: Optional[str]) -> str:
    if dataset_id:
        ds = db.query(UploadedDataset).filter(UploadedDataset.id == dataset_id, UploadedDataset.workspace_id == workspace_id).first()
        if not ds:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found")
        return ds.id
    latest = (
        db.query(UploadedDataset)
        .filter(UploadedDataset.workspace_id == workspace_id, UploadedDataset.status == "processed")
        .order_by(UploadedDataset.created_at.desc())
        .first()
    )
    if not latest:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No processed dataset found in workspace.")
    return latest.id


@router.post("/train")
def train_forecasts(
    payload: ForecastTrainRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ws = assert_workspace_access(db, current_user.id, payload.workspace_id)
    ds_id = _resolve_dataset_id(db, ws.id, payload.dataset_id)
    df = load_campaign_df(db, ws.id, ds_id)
    if df.empty:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Dataset has no processed records.")

    results = {}
    for target in ("customers_acquired", "revenue"):
        res = train_and_forecast(
            df=df,
            workspace_id=ws.id,
            dataset_id=ds_id,
            target=target,
            horizon_days=payload.horizon_days,
        )
        mr = ModelRun(
            workspace_id=ws.id,
            dataset_id=ds_id,
            target=target,
            model_name=res["model_name"],
            model_version=res["model_version"],
            status=res["status"],
            artifact_path=res["artifact_path"],
            train_start=res["train_start"],
            train_end=res["train_end"],
            test_start=res["test_start"],
            test_end=res["test_end"],
            sample_count=res["sample_count"],
            metrics=res["metrics"],
            model_comparison=res["model_comparison"],
            limitations=res["limitations"],
            mlflow_run_id=res["mlflow_run_id"],
        )
        db.add(mr)
        db.flush()

        fc = Forecast(
            workspace_id=ws.id,
            dataset_id=ds_id,
            model_run_id=mr.id,
            target=target,
            horizon_days=payload.horizon_days,
            forecast_points=res["forecast_points"],
            actual_vs_predicted=res["actual_vs_predicted"],
            summary=res["summary"],
        )
        db.add(fc)
        db.flush()

        results[target] = {
            "model_run_id": mr.id,
            "forecast_id": fc.id,
            **res,
            "train_start": str(res["train_start"]) if res["train_start"] else None,
            "train_end": str(res["train_end"]) if res["train_end"] else None,
            "test_start": str(res["test_start"]) if res["test_start"] else None,
            "test_end": str(res["test_end"]) if res["test_end"] else None,
            "created_at": mr.created_at.isoformat(),
        }

    db.add(
        AuditLog(
            workspace_id=ws.id,
            user_id=current_user.id,
            action="forecast.train",
            resource_type="dataset",
            resource_id=ds_id,
            details={"horizon_days": payload.horizon_days},
        )
    )
    db.commit()
    return {"currency": ws.currency, "dataset_id": ds_id, "forecasts": results}


@router.get("/results")
def get_forecast_results(
    workspace_id: str = Query(...),
    dataset_id: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ws = assert_workspace_access(db, current_user.id, workspace_id)
    ds_id = _resolve_dataset_id(db, ws.id, dataset_id)

    out = {}
    for target in ("customers_acquired", "revenue"):
        fc = (
            db.query(Forecast)
            .filter(Forecast.workspace_id == ws.id, Forecast.dataset_id == ds_id, Forecast.target == target)
            .order_by(Forecast.created_at.desc())
            .first()
        )
        if not fc:
            out[target] = None
            continue
        mr = db.query(ModelRun).filter(ModelRun.id == fc.model_run_id).first()
        out[target] = {
            "model_run_id": mr.id if mr else None,
            "forecast_id": fc.id,
            "target": target,
            "model_name": mr.model_name if mr else None,
            "model_version": mr.model_version if mr else None,
            "status": mr.status if mr else None,
            "train_start": str(mr.train_start) if mr and mr.train_start else None,
            "train_end": str(mr.train_end) if mr and mr.train_end else None,
            "test_start": str(mr.test_start) if mr and mr.test_start else None,
            "test_end": str(mr.test_end) if mr and mr.test_end else None,
            "sample_count": mr.sample_count if mr else 0,
            "metrics": mr.metrics if mr else {},
            "model_comparison": mr.model_comparison if mr else [],
            "limitations": mr.limitations if mr else [],
            "actual_vs_predicted": fc.actual_vs_predicted,
            "forecast_points": fc.forecast_points,
            "summary": fc.summary,
            "created_at": fc.created_at.isoformat(),
        }
    return {"currency": ws.currency, "dataset_id": ds_id, "forecasts": out}


@router.post("/predict")
def predict_spend_scenario(
    payload: ForecastPredictRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ws = assert_workspace_access(db, current_user.id, payload.workspace_id)
    ds_id = _resolve_dataset_id(db, ws.id, payload.dataset_id)
    df = load_campaign_df(db, ws.id, ds_id)

    preds = {}
    for target in ("customers_acquired", "revenue"):
        mr = (
            db.query(ModelRun)
            .filter(ModelRun.workspace_id == ws.id, ModelRun.dataset_id == ds_id, ModelRun.target == target)
            .order_by(ModelRun.created_at.desc())
            .first()
        )
        preds[target] = predict_with_spend_scenario(
            df=df,
            artifact_path=mr.artifact_path if mr else None,
            target=target,
            planned_spend=payload.planned_spend,
            horizon_days=payload.horizon_days,
            channel=payload.channel,
        )
    return {"currency": ws.currency, "dataset_id": ds_id, "predictions": preds}
