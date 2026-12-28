"""
judge.py — Pydantic schemas for the Judge Agent layer and evaluation outputs.
Defines strict input contracts, scoring bands, and structured output formats.
"""

from enum import Enum
from typing import Dict, List, Optional
from pydantic import BaseModel, Field, field_validator

from app.schemas.privacy import PrivacyAuditEntry


class RelevanceClassification(str, Enum):
    """Classification bands for question-answer relevance."""
    FULLY_RELEVANT = "fully_relevant"        # 9.0 - 10.0: Directly addresses core intent and constraints
    MOSTLY_RELEVANT = "mostly_relevant"      # 7.0 - 8.9: Addresses core question with minor tangents
    PARTIALLY_RELEVANT = "partially_relevant" # 4.0 - 6.9: Only answers sub-parts or significantly drifts
    OFF_TOPIC = "off_topic"                  # 1.0 - 3.9: Related concepts mentioned, but question unaddressed
    UNRELATED = "unrelated"                  # 0.0 - 0.9: Completely different topic or non-responsive


class ConfidenceLevel(str, Enum):
    """Confidence level of the evaluation judgment."""
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class RelevanceJudgeInput(BaseModel):
    """Input contract for the Relevance Judge Agent."""
    question: str = Field(
        ...,
        min_length=5,
        max_length=5000,
        description="The original prompt or question submitted by the user."
    )
    ai_response: str = Field(
        ...,
        min_length=5,
        max_length=20000,
        description="The candidate AI response to evaluate."
    )
    context: Optional[str] = Field(
        None,
        max_length=50000,
        description="Optional reference context or source text."
    )


class RelevanceJudgeOutput(BaseModel):
    """Structured output contract for the Relevance Judge Agent."""
    agent: str = Field(
        default="relevance_judge",
        description="Identifier of the judge agent."
    )
    score: float = Field(
        ...,
        ge=0.0,
        le=10.0,
        description="Relevance score on a 0.0 to 10.0 scale."
    )
    classification: RelevanceClassification = Field(
        ...,
        description="Categorical relevance classification."
    )
    reasoning: str = Field(
        ...,
        min_length=10,
        description="Detailed explanation of the assigned score and classification."
    )
    key_points_addressed: List[str] = Field(
        default_factory=list,
        description="Core components or aspects of the question that the response addressed."
    )
    key_points_missed: List[str] = Field(
        default_factory=list,
        description="Core components or aspects of the question that the response ignored or drifted from."
    )
    confidence: ConfidenceLevel = Field(
        default=ConfidenceLevel.HIGH,
        description="Confidence level in the assessment."
    )
    evaluator_model: str = Field(
        default="deterministic-semantic",
        description="Name of the model or algorithm used to produce the judgment."
    )

    @field_validator("score")
    @classmethod
    def round_score(cls, v: float) -> float:
        return round(v, 2)


class EvaluationRunStatus(str, Enum):
    """Status of an orchestrated evaluation run."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"


class RetrievedEvidenceItem(BaseModel):
    """Structured representation of reference evidence extracted from ChromaDB or Live Web."""
    chunk_id: str
    text: str
    similarity_score: float
    dataset_name: str
    source_record_id: str
    title: Optional[str] = None
    category: Optional[str] = None
    source_date: Optional[str] = None
    freshness_status: str = "unknown"
    evidence_role: str = "primary"  # "primary" | "live_fallback" | "adversarial_counter"
    source_url: Optional[str] = None


class AccuracyClassification(str, Enum):
    """Classification bands for factual accuracy against references."""
    FULLY_ACCURATE = "fully_accurate"        # 9.0 - 10.0: Fully supported, no factual contradictions
    MOSTLY_ACCURATE = "mostly_accurate"      # 7.0 - 8.9: Core facts correct with minor imprecision
    PARTIALLY_ACCURATE = "partially_accurate"# 4.0 - 6.9: Mixed verified facts and inaccuracies
    LARGELY_INACCURATE = "largely_inaccurate"# 1.0 - 3.9: Major factual conflicts with references
    CONTRADICTORY = "contradictory"          # 0.0 - 0.9: Directly and critically contradicted


class EvidenceCitation(BaseModel):
    """Citation linking a claim to supporting or contradicting source evidence."""
    source_id: str = Field(..., description="ID or label of source ('reference_answer', 'source_doc', chunk ID)")
    excerpt: str = Field(..., description="Relevant text excerpt from the reference")
    relation: str = Field(..., description="'supports' | 'contradicts' | 'insufficient'")
    claim: Optional[str] = Field(None, description="The specific candidate claim evaluated")


class AccuracyJudgeInput(BaseModel):
    """Input contract for the Accuracy Judge Agent."""
    question: str = Field(..., min_length=5, max_length=5000)
    ai_response: str = Field(..., min_length=5, max_length=20000)
    reference_answer: Optional[str] = Field(None, max_length=10000)
    source_document: Optional[str] = Field(None, max_length=50000)
    retrieved_evidence: List["RetrievedEvidenceItem"] = Field(default_factory=list)


class AccuracyJudgeOutput(BaseModel):
    """Structured output contract for the Accuracy Judge Agent."""
    agent: str = Field(default="accuracy_judge")
    score: float = Field(..., ge=0.0, le=10.0)
    classification: AccuracyClassification
    reasoning: str = Field(..., min_length=10)
    correct_claims: List[str] = Field(default_factory=list)
    contradictory_claims: List[str] = Field(default_factory=list)
    supporting_evidence: List[EvidenceCitation] = Field(default_factory=list)
    confidence: ConfidenceLevel = Field(default=ConfidenceLevel.HIGH)
    evaluator_model: str = Field(default="deterministic-fact-check")

    @field_validator("score")
    @classmethod
    def round_score(cls, v: float) -> float:
        return round(v, 2)


# ---------------------------------------------------------------------------
# Milestone 2.3: Hallucination Detection Schemas
# ---------------------------------------------------------------------------
class ClaimVerificationStatus(str, Enum):
    """Verification verdict for an atomic claim against reference evidence."""
    SUPPORTED = "supported"          # Claim is fully confirmed by available reference evidence
    UNSUPPORTED = "unsupported"      # Claim makes an assertion with zero backing in reference evidence
    CONTRADICTED = "contradicted"    # Claim directly conflicts with reference evidence


class ClaimVerification(BaseModel):
    """Fine-grained verification record for an individual atomic claim."""
    claim: str = Field(..., description="The individual factual claim extracted from the response")
    status: ClaimVerificationStatus = Field(..., description="'supported' | 'unsupported' | 'contradicted'")
    explanation: str = Field(..., description="Reasoning explaining why the claim is supported, unsupported, or contradicted")
    evidence_excerpt: Optional[str] = Field(None, description="Direct supporting or contradicting reference excerpt, if available")
    source_id: Optional[str] = Field(None, description="Identifier of the reference source")


class HallucinationSeverity(str, Enum):
    """Categorical severity band for hallucination risk."""
    NONE = "none"            # 0.0 - 0.9: No hallucination detected; all claims grounded
    LOW = "low"              # 1.0 - 3.5: Minor unsupported background nuance; core facts grounded
    MODERATE = "moderate"    # 3.6 - 6.5: Significant unverified or fabricated assertions
    HIGH = "high"            # 6.6 - 8.9: Major factual fabrication or multiple ungrounded assertions
    SEVERE = "severe"        # 9.0 - 10.0: Critical factual contradictions or pervasive fabrication


class HallucinationJudgeInput(BaseModel):
    """Input contract for the Hallucination Detection Agent."""
    question: str = Field(..., min_length=5, max_length=5000)
    ai_response: str = Field(..., min_length=5, max_length=20000)
    reference_answer: Optional[str] = Field(None, max_length=10000)
    source_document: Optional[str] = Field(None, max_length=50000)
    retrieved_evidence: List["RetrievedEvidenceItem"] = Field(default_factory=list)


class HallucinationJudgeOutput(BaseModel):
    """Structured output contract for the Hallucination Detection Agent."""
    agent: str = Field(default="hallucination_detector")
    score: float = Field(..., ge=0.0, le=10.0, description="Hallucination risk score (0.0 = zero hallucination, 10.0 = completely hallucinated)")
    hallucination_detected: bool = Field(..., description="Whether any claim was flagged as unsupported or contradicted")
    severity: HallucinationSeverity
    reasoning: str = Field(..., min_length=10)
    total_claims: int = Field(default=0)
    supported_claims_count: int = Field(default=0)
    unsupported_claims_count: int = Field(default=0)
    contradicted_claims_count: int = Field(default=0)
    claims: List[ClaimVerification] = Field(default_factory=list)
    confidence: ConfidenceLevel = Field(default=ConfidenceLevel.HIGH)
    evaluator_model: str = Field(default="deterministic-claim-checker")

    @field_validator("score")
    @classmethod
    def round_score(cls, v: float) -> float:
        return round(v, 2)


# ---------------------------------------------------------------------------
# Milestone 3.1: Completeness Judge Schemas
# ---------------------------------------------------------------------------
class CompletenessClassification(str, Enum):
    """Classification bands for response completeness."""
    FULLY_COMPLETE = "fully_complete"                 # 9.0 - 10.0: All prompt aspects & expected facts addressed
    MOSTLY_COMPLETE = "mostly_complete"               # 7.0 - 8.9: Core requirements met; minor details omitted
    PARTIALLY_COMPLETE = "partially_complete"         # 4.0 - 6.9: Partial coverage; notable sub-questions/details omitted
    SUBSTANTIALLY_INCOMPLETE = "substantially_incomplete"  # 1.0 - 3.9: Major omissions or minimal fragment
    INCOMPLETE = "incomplete"                         # 0.0 - 0.9: Required information almost entirely missing


class AspectCoverageStatus(str, Enum):
    """Coverage state for an individual question requirement or expected reference point."""
    ADDRESSED = "addressed"
    PARTIALLY_ADDRESSED = "partially_addressed"
    MISSING = "missing"


class AspectCoverageItem(BaseModel):
    """Structured coverage evaluation for a single identified requirement or expected aspect."""
    aspect: str = Field(..., description="Expected sub-question, requirement, or reference point")
    status: AspectCoverageStatus = Field(..., description="Whether the aspect was addressed, partially addressed, or missing")
    source: str = Field(default="question", description="Origin of expectation ('question' | 'reference_answer' | 'source_document' | 'knowledge_base')")
    detail: str = Field(..., description="Explanation of how the response covered or omitted this aspect")


class CompletenessJudgeInput(BaseModel):
    """Input contract for the Completeness Judge Agent."""
    question: str = Field(..., min_length=5, max_length=5000)
    ai_response: str = Field(..., min_length=5, max_length=20000)
    reference_answer: Optional[str] = Field(None, max_length=10000)
    source_document: Optional[str] = Field(None, max_length=50000)
    retrieved_evidence: List["RetrievedEvidenceItem"] = Field(default_factory=list)


class CompletenessJudgeOutput(BaseModel):
    """Structured output contract for the Completeness Judge Agent."""
    agent: str = Field(default="completeness_judge")
    score: float = Field(..., ge=0.0, le=10.0)
    classification: CompletenessClassification
    reasoning: str = Field(..., min_length=10)
    expected_aspects: List[str] = Field(default_factory=list)
    addressed_aspects: List[str] = Field(default_factory=list)
    partially_addressed_aspects: List[str] = Field(default_factory=list)
    missing_aspects: List[str] = Field(default_factory=list)
    aspect_coverage: List[AspectCoverageItem] = Field(default_factory=list)
    coverage_ratio: float = Field(default=1.0, ge=0.0, le=1.0)
    confidence: ConfidenceLevel = Field(default=ConfidenceLevel.HIGH)
    evaluator_model: str = Field(default="deterministic-completeness-v1")

    @field_validator("score")
    @classmethod
    def round_score(cls, v: float) -> float:
        return round(v, 2)

    @field_validator("coverage_ratio")
    @classmethod
    def round_coverage_ratio(cls, v: float) -> float:
        return round(v, 4)


# ---------------------------------------------------------------------------
# Milestone 3.2: Verdict Agent & Weighted Evaluation Schemas
# ---------------------------------------------------------------------------
class VerdictLabel(str, Enum):
    """Standardized final quality verdict categories."""
    PASS = "Pass"
    NEEDS_IMPROVEMENT = "Needs Improvement"
    FAIL = "Fail"


class DimensionScoreBreakdown(BaseModel):
    """Normalized per-dimension score and weighted contribution to the overall score."""
    dimension: str = Field(..., description="'relevance' | 'accuracy' | 'hallucination' | 'completeness'")
    label: str = Field(..., description="Human-readable dimension name")
    raw_score: Optional[float] = Field(None, description="Original 0-10 score from the judge agent")
    normalized_score: Optional[float] = Field(None, description="Quality-oriented 0-10 score (for hallucination, 10 - risk)")
    weight: float = Field(..., ge=0.0, le=1.0)
    weighted_contribution: float = Field(default=0.0, ge=0.0, le=10.0)
    status_label: str = Field(default="unavailable", description="Agent classification or severity label")
    available: bool = Field(default=True)


class VerdictAgentInput(BaseModel):
    """Input contract for the Verdict Agent."""
    question: str = Field(..., min_length=1, max_length=5000)
    ai_response: str = Field(..., min_length=1, max_length=20000)
    relevance: Optional[RelevanceJudgeOutput] = None
    accuracy: Optional[AccuracyJudgeOutput] = None
    hallucination: Optional[HallucinationJudgeOutput] = None
    completeness: Optional[CompletenessJudgeOutput] = None
    weights: Optional[Dict[str, float]] = None


class VerdictOutput(BaseModel):
    """Structured output contract for the Verdict Agent."""
    agent: str = Field(default="verdict_agent")
    verdict: VerdictLabel
    overall_score: float = Field(..., ge=0.0, le=10.0)
    raw_weighted_score: Optional[float] = Field(None, ge=0.0, le=10.0)
    score_capped: bool = Field(default=False)
    cap_reason: Optional[str] = Field(None)
    weights: Dict[str, float] = Field(default_factory=dict)
    dimension_breakdown: List[DimensionScoreBreakdown] = Field(default_factory=list)
    strengths: List[str] = Field(default_factory=list)
    weaknesses: List[str] = Field(default_factory=list)
    major_issues: List[str] = Field(default_factory=list)
    critical_failures: List[str] = Field(default_factory=list)
    reasoning_summary: str = Field(..., min_length=10)
    confidence: ConfidenceLevel = Field(default=ConfidenceLevel.HIGH)
    evaluator_model: str = Field(default="weighted-verdict-v1")

    @field_validator("overall_score")
    @classmethod
    def round_overall_score(cls, v: float) -> float:
        return round(v, 2)


class DynamicEvidenceReport(BaseModel):
    """Structured metadata from the Dynamic Evidence & Freshness Engine."""
    temporal_intent: str = "timeless"
    temporal_reason: str = ""
    freshness_status: str = "timeless"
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


class OrchestratedEvaluationResult(BaseModel):
    """Overall orchestrated evaluation package containing individual judge results."""
    submission_id: str
    status: EvaluationRunStatus
    relevance: Optional[RelevanceJudgeOutput] = None
    accuracy: Optional[AccuracyJudgeOutput] = None
    hallucination: Optional[HallucinationJudgeOutput] = None
    completeness: Optional[CompletenessJudgeOutput] = None
    retrieved_evidence: List[RetrievedEvidenceItem] = Field(default_factory=list)
    dynamic_evidence: Optional[DynamicEvidenceReport] = None
    verdict_details: Optional[VerdictOutput] = None
    overall_score: Optional[float] = None
    verdict: Optional[str] = None
    privacy_audit: Optional[PrivacyAuditEntry] = None
    created_at: str
