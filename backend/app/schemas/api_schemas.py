from datetime import date, datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# --- Auth ---
class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str
    full_name: str
    is_active: bool
    created_at: datetime


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# --- Workspaces ---
class WorkspaceCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    description: Optional[str] = Field(default=None, max_length=500)
    currency: str = Field(default="USD", min_length=3, max_length=5)


class WorkspaceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    description: Optional[str] = None
    currency: str
    owner_id: str
    created_at: datetime
    updated_at: datetime
    dataset_count: int = 0


# --- Datasets ---
class DatasetColumnOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    source_name: str
    mapped_field: Optional[str] = None
    detected_type: str
    null_count: int
    unique_count: int
    sample_values: Optional[List[Any]] = None
    confidence: float


class DatasetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    workspace_id: str
    name: str
    original_filename: str
    file_size_bytes: int
    row_count: int
    processed_row_count: int
    status: str
    is_demo: bool
    column_mapping: Optional[Dict[str, str]] = None
    validation_report: Optional[Dict[str, Any]] = None
    processing_metadata: Optional[Dict[str, Any]] = None
    date_start: Optional[date] = None
    date_end: Optional[date] = None
    created_at: datetime
    updated_at: datetime
    columns: List[DatasetColumnOut] = Field(default_factory=list)


class DatasetValidateRequest(BaseModel):
    column_mapping: Optional[Dict[str, str]] = None


class DatasetProcessRequest(BaseModel):
    column_mapping: Optional[Dict[str, str]] = None
    drop_duplicates: bool = True
    drop_negative_rows: bool = True
    default_currency: Optional[str] = None


# --- Forecasting ---
class ForecastTrainRequest(BaseModel):
    workspace_id: str
    dataset_id: Optional[str] = None
    horizon_days: int = Field(default=30, ge=7, le=180)


class ForecastPredictRequest(BaseModel):
    workspace_id: str
    dataset_id: Optional[str] = None
    planned_spend: float = Field(..., gt=0)
    channel: Optional[str] = None
    horizon_days: int = Field(default=30, ge=1, le=180)


# --- Optimization ---
class ChannelConstraint(BaseModel):
    channel: str
    min_spend: Optional[float] = Field(default=None, ge=0)
    max_spend: Optional[float] = Field(default=None, ge=0)
    current_spend: Optional[float] = Field(default=None, ge=0)


class OptimizerRequest(BaseModel):
    workspace_id: str
    dataset_id: Optional[str] = None
    total_budget: float = Field(..., gt=0)
    objective: str = Field(default="revenue", pattern="^(revenue|customers|conversions)$")
    channels: Optional[List[str]] = None
    constraints: Optional[List[ChannelConstraint]] = None
    manual_allocations: Optional[Dict[str, float]] = None
    scenario_name: Optional[str] = None
    save_scenario: bool = False


# --- AI / LangGraph ---
class AIAnalyzeRequest(BaseModel):
    workspace_id: str
    dataset_id: Optional[str] = None


class AIChatRequest(BaseModel):
    workspace_id: str
    dataset_id: Optional[str] = None
    conversation_id: Optional[str] = None
    message: str = Field(..., min_length=1, max_length=2000)


class AgentFinding(BaseModel):
    agent_name: str
    title: str
    summary: str
    key_points: List[str] = Field(default_factory=list)
    metrics_cited: Dict[str, Any] = Field(default_factory=dict)
    warnings: List[str] = Field(default_factory=list)
    confidence: str = "medium"


class PrioritizedRecommendation(BaseModel):
    priority: int
    title: str
    category: str
    action: str
    rationale: str
    expected_impact: str
    effort: str = "medium"


class ExecutiveReportOutput(BaseModel):
    headline: str
    executive_summary: str
    key_wins: List[str]
    key_risks: List[str]
    recommendations: List[PrioritizedRecommendation]
    data_limitations: List[str]


# --- Reports ---
class ReportGenerateRequest(BaseModel):
    workspace_id: str
    dataset_id: Optional[str] = None
    title: Optional[str] = None
    run_ai: bool = True
    period_start: Optional[date] = None
    period_end: Optional[date] = None
