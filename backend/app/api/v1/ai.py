from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.agents.assistant import answer_marketing_question
from app.agents.marketing_graph import run_marketing_intelligence_workflow
from app.core.database import get_db
from app.core.rate_limit import rate_limiter
from app.core.security import assert_workspace_access, get_current_user
from app.models.db_models import (
    AgentRun,
    Conversation,
    Forecast,
    Message,
    ModelRun,
    UploadedDataset,
    User,
)
from app.schemas.api_schemas import AIAnalyzeRequest, AIChatRequest
from app.services.analytics_engine import compute_overview, load_campaign_df
from app.services.optimizer import optimize_budget

router = APIRouter(prefix="/ai", tags=["AI & Agents"])


@router.post("/analyze")
def run_ai_analysis(
    payload: AIAnalyzeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rate_limiter.check(f"ai:{current_user.id}")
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
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No processed dataset found in workspace.")

    df = load_campaign_df(db, ws.id, ds.id)
    if df.empty:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Dataset has no processed records.")

    overview = compute_overview(df)

    # Pull latest ML forecasts if available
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
        return {
            "model_name": mr.model_name if mr else None,
            "status": mr.status if mr else None,
            "metrics": mr.metrics if mr else {},
            "limitations": mr.limitations if mr else [],
            "summary": fc.summary,
        }

    fc_cust = _latest_fc("customers_acquired")
    fc_rev = _latest_fc("revenue")

    days_total = max(1, int(df["date"].nunique()))
    monthly_budget = max(100.0, float(df["spend"].sum()) * (30.0 / days_total))
    opt = optimize_budget(df, total_budget=monthly_budget, objective="revenue")

    run = AgentRun(workspace_id=ws.id, dataset_id=ds.id, status="running")
    db.add(run)
    db.flush()

    try:
        wf = run_marketing_intelligence_workflow(
            workspace_id=ws.id,
            dataset_id=ds.id,
            currency=ws.currency,
            data_quality=ds.validation_report or {},
            overview=overview,
            forecast_customers=fc_cust,
            forecast_revenue=fc_rev,
            optimization=opt,
        )
        run.status = "completed"
        run.mode = wf["mode"]
        run.llm_model = wf["llm_model"]
        run.agent_outputs = wf["agent_outputs"]
        run.final_report = wf["final_report"]
        run.execution_trace = wf["execution_trace"]
        run.completed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(run)
    except Exception as exc:
        run.status = "failed"
        run.error_message = str(exc)
        db.commit()
        raise HTTPException(status_code=500, detail=f"Agent workflow failed: {exc}")

    return {
        "id": run.id,
        "workspace_id": run.workspace_id,
        "dataset_id": run.dataset_id,
        "status": run.status,
        "mode": run.mode,
        "llm_model": run.llm_model,
        "agent_outputs": run.agent_outputs,
        "final_report": run.final_report,
        "execution_trace": run.execution_trace,
        "created_at": run.created_at.isoformat(),
        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
    }


@router.get("/runs/{run_id}")
def get_agent_run(
    run_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    run = db.query(AgentRun).filter(AgentRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent run not found")
    assert_workspace_access(db, current_user.id, run.workspace_id)
    return {
        "id": run.id,
        "workspace_id": run.workspace_id,
        "dataset_id": run.dataset_id,
        "status": run.status,
        "mode": run.mode,
        "llm_model": run.llm_model,
        "agent_outputs": run.agent_outputs,
        "final_report": run.final_report,
        "execution_trace": run.execution_trace,
        "created_at": run.created_at.isoformat(),
        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
    }


@router.post("/chat")
def chat_with_assistant(
    payload: AIChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rate_limiter.check(f"chat:{current_user.id}")
    ws = assert_workspace_access(db, current_user.id, payload.workspace_id)

    conv = None
    if payload.conversation_id:
        conv = db.query(Conversation).filter(
            Conversation.id == payload.conversation_id,
            Conversation.workspace_id == ws.id,
            Conversation.user_id == current_user.id,
        ).first()
    if not conv:
        conv = Conversation(
            workspace_id=ws.id,
            user_id=current_user.id,
            title=payload.message[:60].strip() or "Marketing Assistant",
        )
        db.add(conv)
        db.flush()

    prev_msgs = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(Message.created_at.asc())
        .limit(10)
        .all()
    )
    history = [{"role": m.role, "content": m.content} for m in prev_msgs]

    user_msg = Message(conversation_id=conv.id, role="user", content=payload.message)
    db.add(user_msg)
    db.flush()

    resp = answer_marketing_question(
        db=db,
        workspace_id=ws.id,
        dataset_id=payload.dataset_id,
        currency=ws.currency,
        question=payload.message,
        history=history,
    )

    asst_msg = Message(
        conversation_id=conv.id,
        role="assistant",
        content=resp["answer"],
        tool_calls=resp["tool_calls"],
        data_citations=resp["data_citations"],
        mode=resp["mode"],
    )
    db.add(asst_msg)
    db.commit()
    db.refresh(asst_msg)

    return {
        "conversation_id": conv.id,
        "message": {
            "id": asst_msg.id,
            "role": asst_msg.role,
            "content": asst_msg.content,
            "tool_calls": asst_msg.tool_calls,
            "data_citations": asst_msg.data_citations,
            "mode": asst_msg.mode,
            "created_at": asst_msg.created_at.isoformat(),
        },
    }


@router.get("/conversations")
def list_conversations(
    workspace_id: str = Query(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ws = assert_workspace_access(db, current_user.id, workspace_id)
    convs = (
        db.query(Conversation)
        .filter(Conversation.workspace_id == ws.id, Conversation.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc())
        .limit(20)
        .all()
    )
    result = []
    for c in convs:
        msgs = (
            db.query(Message)
            .filter(Message.conversation_id == c.id)
            .order_by(Message.created_at.asc())
            .all()
        )
        result.append(
            {
                "id": c.id,
                "title": c.title,
                "created_at": c.created_at.isoformat(),
                "messages": [
                    {
                        "id": m.id,
                        "role": m.role,
                        "content": m.content,
                        "tool_calls": m.tool_calls,
                        "mode": m.mode,
                        "created_at": m.created_at.isoformat(),
                    }
                    for m in msgs
                ],
            }
        )
    return {"conversations": result}
