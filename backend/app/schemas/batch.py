"""
schemas/batch.py — Pydantic schemas for Milestone 3.4 Batch Evaluation Module.
"""

from datetime import datetime
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field

from app.schemas.judge import OrchestratedEvaluationResult


class BatchStatus(str, Enum):
    """Lifecycle status of a batch evaluation run."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    COMPLETED_WITH_ERRORS = "completed_with_errors"
    FAILED = "failed"


class BatchItemStatus(str, Enum):
    """Lifecycle status of a single row within a batch evaluation."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    INVALID = "invalid"
    FAILED = "failed"


class BatchValidationErrorItem(BaseModel):
    """Validation issue found during CSV preprocessing."""
    row_index: int
    record_identifier: str
    field: str
    error: str


class BatchAggregatedStats(BaseModel):
    """Aggregated statistics computed across evaluated records in a batch."""
    total_rows: int = 0
    valid_rows: int = 0
    invalid_rows: int = 0
    processed_rows: int = 0
    completed_rows: int = 0
    failed_rows: int = 0

    average_relevance_score: Optional[float] = None
    average_accuracy_score: Optional[float] = None
    average_hallucination_score: Optional[float] = None
    average_completeness_score: Optional[float] = None
    average_overall_score: Optional[float] = None

    pass_count: int = 0
    needs_improvement_count: int = 0
    fail_count: int = 0

    hallucination_detected_count: int = 0
    hallucination_frequency_pct: float = 0.0


class BatchItemSummary(BaseModel):
    """Row-level summary displayed in the Batch Evaluation results table."""
    id: int
    row_index: int
    record_identifier: str
    submission_id: Optional[int] = None
    question: str
    ai_response: str
    reference_answer: Optional[str] = None
    source_document: Optional[str] = None
    status: str
    error_message: Optional[str] = None
    relevance_score: Optional[float] = None
    accuracy_score: Optional[float] = None
    hallucination_score: Optional[float] = None
    completeness_score: Optional[float] = None
    overall_score: Optional[float] = None
    verdict_label: Optional[str] = None
    hallucination_detected: Optional[bool] = None

    model_config = {"from_attributes": True}


class BatchItemDetail(BatchItemSummary):
    """Full inspection record for a single batch row, including multi-agent output."""
    evaluation_result: Optional[OrchestratedEvaluationResult] = None


class BatchEvaluationResponse(BaseModel):
    """Full status, progress, aggregated statistics, and table items for a batch."""
    id: int
    filename: str
    status: str
    total_rows: int
    valid_rows: int
    invalid_rows: int
    processed_rows: int
    failed_rows: int
    progress_percent: float = Field(default=0.0, ge=0.0, le=100.0)
    stats: Optional[BatchAggregatedStats] = None
    validation_errors: List[BatchValidationErrorItem] = Field(default_factory=list)
    items: List[BatchItemSummary] = Field(default_factory=list)
    created_at: datetime
    completed_at: Optional[datetime] = None


class BatchListItem(BaseModel):
    """Compact summary for listing historical batch evaluation runs."""
    id: int
    filename: str
    status: str
    total_rows: int
    valid_rows: int
    invalid_rows: int
    processed_rows: int
    failed_rows: int
    progress_percent: float = 0.0
    stats: Optional[BatchAggregatedStats] = None
    created_at: datetime
    completed_at: Optional[datetime] = None


class BatchListResponse(BaseModel):
    """List wrapper for batch evaluation runs."""
    items: List[BatchListItem]
    total: int
