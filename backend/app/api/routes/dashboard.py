"""
api/routes/dashboard.py — FastAPI routes for Milestone 4.1 Evaluation Scoring Dashboard.
"""

from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.dashboard import DashboardSummaryResponse
from app.services import dashboard_service

router = APIRouter(prefix="/dashboard", tags=["Dashboard Analytics"])


@router.get(
    "/summary",
    response_model=DashboardSummaryResponse,
    summary="Get Aggregated Evaluation Dashboard Metrics",
    description="Computes pass/fail rates, dimension score averages, distributions, hallucination/omission stats, batch trends, and filterable drill-down records from stored evaluations.",
)
def get_dashboard_summary(
    scope: str = Query(default="all", pattern="^(all|single|batch)$"),
    batch_id: Optional[int] = Query(default=None, ge=1),
    verdict: Optional[str] = Query(default=None),
    min_score: Optional[float] = Query(default=None, ge=0.0, le=10.0),
    max_score: Optional[float] = Query(default=None, ge=0.0, le=10.0),
    hallucination_only: Optional[bool] = Query(default=None),
    db: Session = Depends(get_db),
) -> DashboardSummaryResponse:
    return dashboard_service.get_dashboard_summary(
        db=db,
        scope=scope,
        batch_id=batch_id,
        verdict=verdict,
        min_score=min_score,
        max_score=max_score,
        hallucination_only=hallucination_only,
    )
