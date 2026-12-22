from typing import List

from fastapi import APIRouter, Depends, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import assert_workspace_access, get_current_user
from app.models.db_models import AuditLog, UploadedDataset, User, Workspace, WorkspaceMember
from app.schemas.api_schemas import WorkspaceCreate, WorkspaceOut

router = APIRouter(prefix="/workspaces", tags=["Workspaces"])


def _to_workspace_out(db: Session, ws: Workspace) -> WorkspaceOut:
    ds_count = db.query(func.count(UploadedDataset.id)).filter(UploadedDataset.workspace_id == ws.id).scalar() or 0
    return WorkspaceOut(
        id=ws.id,
        name=ws.name,
        description=ws.description,
        currency=ws.currency,
        owner_id=ws.owner_id,
        created_at=ws.created_at,
        updated_at=ws.updated_at,
        dataset_count=int(ds_count),
    )


@router.post("", response_model=WorkspaceOut, status_code=status.HTTP_201_CREATED)
def create_workspace(
    payload: WorkspaceCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ws = Workspace(
        name=payload.name.strip(),
        description=payload.description.strip() if payload.description else None,
        currency=payload.currency.upper().strip(),
        owner_id=current_user.id,
    )
    db.add(ws)
    db.flush()
    db.add(WorkspaceMember(workspace_id=ws.id, user_id=current_user.id, role="owner"))
    db.add(AuditLog(workspace_id=ws.id, user_id=current_user.id, action="workspace.create", resource_type="workspace", resource_id=ws.id))
    db.commit()
    db.refresh(ws)
    return _to_workspace_out(db, ws)


@router.get("", response_model=List[WorkspaceOut])
def list_workspaces(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    member_ws_ids = (
        db.query(WorkspaceMember.workspace_id)
        .filter(WorkspaceMember.user_id == current_user.id)
        .subquery()
    )
    workspaces = (
        db.query(Workspace)
        .filter((Workspace.owner_id == current_user.id) | (Workspace.id.in_(member_ws_ids)))
        .order_by(Workspace.created_at.desc())
        .all()
    )
    return [_to_workspace_out(db, ws) for ws in workspaces]


@router.get("/{workspace_id}", response_model=WorkspaceOut)
def get_workspace(
    workspace_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ws = assert_workspace_access(db, current_user.id, workspace_id)
    return _to_workspace_out(db, ws)
