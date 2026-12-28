"""
schemas/retrieval.py — Pydantic schemas for semantic retrieval API requests and responses.
"""

from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field, field_validator


class RetrievalQueryRequest(BaseModel):
    """Payload sent by client when requesting semantic reference evidence."""
    query: str = Field(
        ...,
        description="The question, statement, or claim to find evidence for.",
        examples=["What is the capital of France?"],
    )
    top_k: int = Field(
        default=5,
        ge=1,
        le=20,
        description="Number of relevant reference passages to return (1–20).",
    )
    dataset_filter: Optional[str] = Field(
        default=None,
        description="Optional filter by dataset: 'truthfulqa' or 'squad'.",
    )

    @field_validator("query")
    @classmethod
    def validate_query(cls, v: str) -> str:
        cleaned = v.strip() if v else ""
        if not cleaned:
            raise ValueError("Query string must not be empty or whitespace-only.")
        if len(cleaned) < 3:
            raise ValueError("Query must be at least 3 characters long.")
        if len(cleaned) > 2000:
            raise ValueError("Query must not exceed 2000 characters.")
        return cleaned


class EvidencePassageItem(BaseModel):
    """Structured representation of a single retrieved reference passage."""
    chunk_id: str
    text: str
    similarity_score: float
    dataset_name: str
    dataset_split: str
    source_record_id: str
    title: Optional[str] = None
    category: Optional[str] = None
    chunk_index: int = 0
    content_type: str = "context_chunk"
    source_date: Optional[str] = None
    freshness_status: str = "unknown"
    evidence_role: str = "primary"
    source_url: Optional[str] = None
    extra_metadata: Dict[str, Any] = Field(default_factory=dict)


class RetrievalQueryResponse(BaseModel):
    """Response returned by the semantic retrieval endpoint."""
    query: str
    total_retrieved: int
    status: str  # "sufficient" | "insufficient_evidence"
    passages: List[EvidencePassageItem]


class DynamicRetrievalRequest(BaseModel):
    """Request payload for the Dynamic Evidence & Freshness Engine endpoint."""
    query: str = Field(..., min_length=3, max_length=2000)
    ai_response: Optional[str] = Field(
        default=None,
        max_length=20000,
        description="Optional AI response to probe with adversarial counter-evidence queries.",
    )
    top_k: int = Field(default=3, ge=1, le=10)
    enable_live_fallback: bool = Field(default=True)
    enable_adversarial_check: bool = Field(default=True)


class DynamicEvidenceReportSchema(BaseModel):
    """Telemetry produced by Verity's Dynamic Evidence & Freshness Engine."""
    temporal_intent: str = "timeless"  # "time_sensitive" | "timeless"
    temporal_reason: str = ""
    freshness_status: str = "timeless"  # "fresh" | "timeless" | "stale" | "insufficient"
    freshness_warning: Optional[str] = None
    stale_passages_count: int = 0
    live_fallback_triggered: bool = False
    live_fallback_reason: Optional[str] = None
    live_passages_count: int = 0
    adversarial_check_triggered: bool = False
    counter_queries: List[str] = Field(default_factory=list)
    counter_evidence_found: int = 0
    counter_conflicts_detected: int = 0
    adversarial_summary: str = ""


class DynamicRetrievalResponse(BaseModel):
    """Response payload for the Dynamic Evidence & Freshness Engine endpoint."""
    query: str
    total_retrieved: int
    status: str
    dynamic_evidence: DynamicEvidenceReportSchema
    passages: List[EvidencePassageItem]
