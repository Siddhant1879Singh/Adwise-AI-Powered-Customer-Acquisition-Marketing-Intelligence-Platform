from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.agents.marketing_graph import run_marketing_intelligence_workflow
from app.core.database import get_db
from app.core.security import assert_workspace_access, get_current_user
from app.models.db_models import AgentRun, Forecast, ModelRun, Report, UploadedDataset, User
from app.schemas.api_schemas import ReportGenerateRequest
from app.services.analytics_engine import compute_overview, load_campaign_df
from app.services.optimizer import optimize_budget
from app.services.report_exporter import export_report_csv, export_report_pdf

router = APIRouter(prefix="/reports", tags=["Reports"])


@router.post("/generate", status_code=status.HTTP_201_CREATED)
def generate_report(
    payload: ReportGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ws = assert_workspace_access(db, current_user.id, payload.workspace_id)
    ds = None
    if payload.dataset_id:
        ds = db.query(UploadedDataset).filter(
            UploadedDataset.id == payload.dataset_id, UploadedDataset.workspace_id == ws.id
        ).first()
    else:
        ds = (
            db.query(UploadedDataset)
            .filter(UploadedDataset.workspace_id == ws.id, UploadedDataset.status == "processed")
            .order_by(UploadedDataset.created_at.desc())
            .first()
        )
    if not ds:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No processed dataset found.")

    df = load_campaign_df(db, ws.id, ds.id, payload.period_start, payload.period_end)
    if df.empty:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No records in selected date range.")

    overview = compute_overview(df)
    days_total = max(1, int(df["date"].nunique()))
    monthly_budget = max(100.0, float(df["spend"].sum()) * (30.0 / days_total))
    opt = optimize_budget(df, total_budget=monthly_budget, objective="revenue")

    agent_run_id = None
    final_report = None
    agent_outputs = {}

    if payload.run_ai:
        def _latest_fc(target: str):
            fc = (
                db.query(Forecast)
                .filter(Forecast.workspace_id == ws.id, Forecast.dataset_id == ds.id, Forecast.target == target)
                .order_by(Forecast.created_at.desc())
                .first()
            )
            if not fc:
                return None
            mr = db.query(ModelRun).filter(ModelRun.id == fc.model_run_id).first()
            return {"model_name": mr.model_name if mr else None, "status": mr.status if mr else None, "metrics": mr.metrics if mr else {}, "limitations": mr.limitations if mr else [], "summary": fc.summary}

        wf = run_marketing_intelligence_workflow(
            workspace_id=ws.id,
            dataset_id=ds.id,
            currency=ws.currency,
            data_quality=ds.validation_report or {},
            overview=overview,
            forecast_customers=_latest_fc("customers_acquired"),
            forecast_revenue=_latest_fc("revenue"),
            optimization=opt,
        )
        run = AgentRun(
            workspace_id=ws.id,
            dataset_id=ds.id,
            status="completed",
            mode=wf["mode"],
            llm_model=wf["llm_model"],
            agent_outputs=wf["agent_outputs"],
            final_report=wf["final_report"],
            execution_trace=wf["execution_trace"],
            completed_at=datetime.now(timezone.utc),
        )
        db.add(run)
        db.flush()
        agent_run_id = run.id
        final_report = wf["final_report"]
        agent_outputs = wf["agent_outputs"]

    title = payload.title or (final_report.get("headline") if final_report else f"Marketing Report — {ds.name}")
    exec_summary = (
        final_report.get("executive_summary")
        if final_report
        else f"Total Spend: {ws.currency} {overview['metrics']['total_spend']:,.2f}, Revenue: {ws.currency} {overview['metrics']['total_revenue']:,.2f}."
    )

    content = {
        "currency": ws.currency,
        "overview": overview,
        "optimization": opt,
        "agent_outputs": agent_outputs,
        "recommendations": final_report.get("recommendations", []) if final_report else [],
        "key_wins": final_report.get("key_wins", []) if final_report else [],
        "key_risks": final_report.get("key_risks", []) if final_report else [],
        "data_limitations": final_report.get("data_limitations", []) if final_report else [],
    }

    report = Report(
        workspace_id=ws.id,
        dataset_id=ds.id,
        agent_run_id=agent_run_id,
        title=title[:255],
        period_start=df["date"].min(),
        period_end=df["date"].max(),
        executive_summary=exec_summary,
        content=content,
        created_by=current_user.id,
    )
    db.add(report)
    db.commit()
    db.refresh(report)

    return {
        "id": report.id,
        "workspace_id": report.workspace_id,
        "dataset_id": report.dataset_id,
        "agent_run_id": report.agent_run_id,
        "title": report.title,
        "period_start": str(report.period_start) if report.period_start else None,
        "period_end": str(report.period_end) if report.period_end else None,
        "executive_summary": report.executive_summary,
        "content": report.content,
        "created_at": report.created_at.isoformat(),
    }


@router.get("")
def list_reports(
    workspace_id: str = Query(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ws = assert_workspace_access(db, current_user.id, workspace_id)
    reports = (
        db.query(Report)
        .filter(Report.workspace_id == ws.id)
        .order_by(Report.created_at.desc())
        .all()
    )
    return {
        "reports": [
            {
                "id": r.id,
                "title": r.title,
                "period_start": str(r.period_start) if r.period_start else None,
                "period_end": str(r.period_end) if r.period_end else None,
                "executive_summary": r.executive_summary,
                "content": r.content,
                "created_at": r.created_at.isoformat(),
            }
            for r in reports
        ]
    }


@router.get("/{report_id}/export")
def export_report(
    report_id: str,
    format: str = Query(default="pdf", pattern="^(pdf|csv)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    report = db.query(Report).filter(Report.id == report_id).first()
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    assert_workspace_access(db, current_user.id, report.workspace_id)

    if format == "csv":
        data = export_report_csv(report.title, report.content)
        return Response(
            content=data,
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="adwise_report_{report.id[:8]}.csv"'},
        )

    pdf_bytes = export_report_pdf(report.title, report.executive_summary, report.content)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="adwise_report_{report.id[:8]}.pdf"'},
    )
