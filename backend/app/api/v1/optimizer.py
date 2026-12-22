from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import assert_workspace_access, get_current_user
from app.models.db_models import BudgetScenario, User
from app.schemas.api_schemas import OptimizerRequest
from app.services.analytics_engine import load_campaign_df
from app.services.optimizer import optimize_budget

router = APIRouter(prefix="/optimizer", tags=["Budget Optimizer"])


def _run_optimization(db: Session, current_user: User, payload: OptimizerRequest) -> dict:
    ws = assert_workspace_access(db, current_user.id, payload.workspace_id)
    df = load_campaign_df(db, ws.id, payload.dataset_id)
    if df.empty:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No processed campaign data available in this workspace.",
        )

    constraints_dicts = [c.model_dump() for c in payload.constraints] if payload.constraints else None
    result = optimize_budget(
        df=df,
        total_budget=payload.total_budget,
        objective=payload.objective,
        selected_channels=payload.channels,
        constraints_input=constraints_dicts,
        manual_allocations=payload.manual_allocations,
    )
    result["currency"] = ws.currency

    if payload.save_scenario:
        scenario = BudgetScenario(
            workspace_id=ws.id,
            dataset_id=payload.dataset_id,
            name=(payload.scenario_name or f"{payload.objective.title()} Plan ({ws.currency} {payload.total_budget:,.0f})"),
            objective=payload.objective,
            total_budget=payload.total_budget,
            constraints={"channels": payload.channels, "bounds": constraints_dicts or []},
            current_plan=result["current_plan"],
            recommended_plan=result["recommended_plan"],
            channel_allocations=result["channel_allocations"],
            assumptions=result["assumptions"],
            created_by=current_user.id,
        )
        db.add(scenario)
        db.commit()
        db.refresh(scenario)
        result["saved_scenario_id"] = scenario.id

    return result


@router.post("/simulate")
def simulate_budget(
    payload: OptimizerRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _run_optimization(db, current_user, payload)


@router.post("/recommend")
def recommend_budget(
    payload: OptimizerRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _run_optimization(db, current_user, payload)


@router.get("/scenarios")
def list_scenarios(
    workspace_id: str = Query(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ws = assert_workspace_access(db, current_user.id, workspace_id)
    rows = (
        db.query(BudgetScenario)
        .filter(BudgetScenario.workspace_id == ws.id)
        .order_by(BudgetScenario.created_at.desc())
        .limit(25)
        .all()
    )
    return {
        "currency": ws.currency,
        "scenarios": [
            {
                "id": r.id,
                "name": r.name,
                "objective": r.objective,
                "total_budget": r.total_budget,
                "current_plan": r.current_plan,
                "recommended_plan": r.recommended_plan,
                "channel_allocations": r.channel_allocations,
                "assumptions": r.assumptions,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
    }
