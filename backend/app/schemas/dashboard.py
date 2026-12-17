"""
schemas/dashboard.py — Pydantic response contracts for Milestone 4.1 Evaluation Scoring Dashboard.
"""

from datetime import datetime
from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class ScoreBucketItem(BaseModel):
    """Frequency count for a single score band."""
    band: str
    count: int = 0
    percentage: float = 0.0


class DimensionDistribution(BaseModel):
    """Score distribution across quality bands for a single evaluation dimension."""
    dimension: str
    label: str
    average_score: Optional[float] = None
    buckets: List[ScoreBucketItem] = Field(default_factory=list)


class MissingAspectStat(BaseModel):
    """Frequency of a recurring missing or omitted aspect."""
    aspect: str
    count: int


class RecurringIssueItem(BaseModel):
    """Recurring quality weakness detected across evaluated responses."""
    issue_key: str
    label: str
    count: int
    percentage: float


class BatchTrendPoint(BaseModel):
    """Aggregated quality metrics for one batch evaluation run (chronological trend point)."""
    batch_id: int
    filename: str
    status: str
    total_items: int
    completed_items: int
    average_relevance: Optional[float] = None
    average_accuracy: Optional[float] = None
    average_hallucination_risk: Optional[float] = None
    average_completeness: Optional[float] = None
    average_overall_score: Optional[float] = None
    pass_count: int = 0
    needs_improvement_count: int = 0
    fail_count: int = 0
    pass_rate_pct: float = 0.0
    hallucination_frequency_pct: float = 0.0
    created_at: datetime


class BatchFilterOption(BaseModel):
    """Compact batch option for dashboard filtering dropdowns."""
    id: int
    filename: str
    status: str
    completed_items: int
    created_at: datetime


class DashboardRecordItem(BaseModel):
    """Individual evaluation record row for drill-down navigation from the dashboard."""
    submission_id: Optional[int] = None
    batch_id: Optional[int] = None
    batch_item_id: Optional[int] = None
    batch_filename: Optional[str] = None
    record_identifier: str
    source_type: str  # 'single' | 'batch'
    question: str
    relevance_score: Optional[float] = None
    accuracy_score: Optional[float] = None
    hallucination_score: Optional[float] = None
    completeness_score: Optional[float] = None
    overall_score: Optional[float] = None
    verdict_label: Optional[str] = None
    hallucination_detected: bool = False
    unsupported_claims_count: int = 0
    contradicted_claims_count: int = 0
    missing_aspects_count: int = 0
    created_at: datetime


class HallucinationDashboardStats(BaseModel):
    """Claim-level and response-level hallucination metrics."""
    responses_with_hallucinations: int = 0
    hallucination_frequency_pct: float = 0.0
    total_claims_checked: int = 0
    supported_claims: int = 0
    unsupported_claims: int = 0
    contradicted_claims: int = 0
    unsupported_claim_frequency_pct: float = 0.0
    severity_breakdown: Dict[str, int] = Field(default_factory=dict)


class CompletenessDashboardStats(BaseModel):
    """Aspect-level and response-level completeness omission metrics."""
    responses_with_omissions: int = 0
    omission_frequency_pct: float = 0.0
    total_aspects_checked: int = 0
    addressed_aspects_count: int = 0
    partial_aspects_count: int = 0
    missing_aspects_count: int = 0
    top_missing_aspects: List[MissingAspectStat] = Field(default_factory=list)


class DashboardSummaryResponse(BaseModel):
    """Complete aggregated analytics payload powering the Evaluation Scoring Dashboard."""
    total_evaluated: int = 0
    single_count: int = 0
    batch_item_count: int = 0
    total_batches: int = 0

    pass_count: int = 0
    needs_improvement_count: int = 0
    fail_count: int = 0
    pass_rate_pct: float = 0.0
    needs_improvement_rate_pct: float = 0.0
    fail_rate_pct: float = 0.0

    average_relevance_score: Optional[float] = None
    average_accuracy_score: Optional[float] = None
    average_hallucination_score: Optional[float] = None
    average_completeness_score: Optional[float] = None
    average_overall_score: Optional[float] = None

    score_distributions: List[DimensionDistribution] = Field(default_factory=list)
    hallucination_stats: HallucinationDashboardStats = Field(default_factory=HallucinationDashboardStats)
    completeness_stats: CompletenessDashboardStats = Field(default_factory=CompletenessDashboardStats)
    batch_trends: List[BatchTrendPoint] = Field(default_factory=list)
    recurring_issues: List[RecurringIssueItem] = Field(default_factory=list)
    available_batches: List[BatchFilterOption] = Field(default_factory=list)
    records: List[DashboardRecordItem] = Field(default_factory=list)
