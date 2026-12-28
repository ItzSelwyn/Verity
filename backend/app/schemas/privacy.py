"""
schemas/privacy.py — Pydantic schemas for Privacy Guard & Safe Auditing.
"""

from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional

from pydantic import BaseModel, Field, field_validator


class RedactionMode(str, Enum):
    """Supported local redaction strategies."""

    MASK = "mask"
    PLACEHOLDER = "placeholder"
    HASH_TOKEN = "hash_token"


class EntityType(str, Enum):
    """Sensitive entity categories detected by Privacy Guard."""

    EMAIL = "email"
    PHONE = "phone"
    GOV_ID = "gov_id"
    FINANCIAL_CARD = "financial_card"
    API_KEY_TOKEN = "api_key_token"
    CUSTOM = "custom"


class ExposureRiskLevel(str, Enum):
    """Risk classification derived from detected sensitive entity types and counts."""

    NONE = "none"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class CustomPatternRule(BaseModel):
    """User-configurable custom regex rule for Privacy Guard."""

    name: str = Field(
        default="custom",
        min_length=1,
        max_length=40,
        description="Label for the custom pattern (used in counts and placeholders).",
    )
    pattern: str = Field(
        ...,
        min_length=1,
        max_length=300,
        description="Regular expression pattern to detect.",
    )

    @field_validator("name", mode="before")
    @classmethod
    def sanitize_name(cls, v: str) -> str:
        cleaned = "".join(ch if ch.isalnum() or ch in ("_", "-") else "_" for ch in str(v).strip())
        return cleaned.lower() or "custom"


class PrivacyScopeNotice(BaseModel):
    """Honest security & scope boundaries for local Privacy Guard & Safe Auditing."""

    runs_locally: bool = True
    processing_mechanism: str = (
        "Deterministic local regex + Luhn validation and SHA-256 payload digesting"
    )
    protected_categories: List[str] = Field(
        default_factory=lambda: [
            "Email addresses",
            "Phone numbers",
            "Government / ID numbers (SSN, Aadhaar, PAN, labeled IDs)",
            "Financial / payment card numbers (Luhn-validated)",
            "API keys, bearer tokens, JWTs, and labeled passwords/secrets",
            "Configurable custom regex patterns",
        ]
    )
    limitations: List[str] = Field(
        default_factory=lambda: [
            "Pattern-based local redaction and SHA-256 hashing are NOT homomorphic encryption or zero-knowledge proofs.",
            "Does not guarantee HIPAA, GDPR, SOC2, or other regulatory compliance.",
            "Unstructured or obfuscated secrets not matching configured patterns may not be detected.",
        ]
    )


class PrivacyScanRequest(BaseModel):
    """Request payload for scanning and redacting text via Privacy Guard."""

    text: str = Field(
        ...,
        min_length=1,
        max_length=100000,
        description="Text to scan and redact locally before evaluation or logging.",
    )
    mode: RedactionMode = Field(
        default=RedactionMode.PLACEHOLDER,
        description="Redaction strategy: mask, placeholder, or hash_token.",
    )
    custom_patterns: List[CustomPatternRule] = Field(
        default_factory=list,
        max_length=20,
        description="Optional custom regex patterns to detect and redact.",
    )
    record_audit: bool = Field(
        default=True,
        description="Whether to persist a privacy-preserving audit trail entry.",
    )
    action: str = Field(
        default="privacy_scan",
        max_length=64,
        description="Audit action label.",
    )


class PrivacyScanResponse(BaseModel):
    """Result of a local Privacy Guard scan (never includes raw secret values)."""

    redacted_text: str
    redaction_applied: bool
    mode: RedactionMode
    total_entities_detected: int
    entity_counts: Dict[str, int]
    exposure_risk_level: ExposureRiskLevel
    payload_sha256: str
    summary_status: str
    audit_id: Optional[str] = None
    scope_notice: PrivacyScopeNotice = Field(default_factory=PrivacyScopeNotice)


class PrivacyAuditEntry(BaseModel):
    """Safe audit trail entry returned by audit endpoints (zero raw sensitive payloads)."""

    audit_id: str
    timestamp: datetime
    action: str
    submission_id: Optional[int] = None
    redaction_mode: str
    redaction_applied: bool
    total_entities_detected: int
    entity_counts: Dict[str, int]
    payload_sha256: str
    exposure_risk_level: ExposureRiskLevel
    summary_status: str
    processing_scope: str

    model_config = {"from_attributes": True}


class PrivacyAuditListResponse(BaseModel):
    """Paginated list of privacy-preserving audit entries."""

    items: List[PrivacyAuditEntry]
    total: int
    limit: int
    offset: int
    scope_notice: PrivacyScopeNotice = Field(default_factory=PrivacyScopeNotice)


class PrivacyAuditSummaryResponse(BaseModel):
    """Aggregate metrics across all recorded privacy audit entries."""

    total_audits: int
    redacted_audits: int
    clean_audits: int
    total_entities_redacted: int
    entity_counts_by_type: Dict[str, int]
    risk_level_counts: Dict[str, int]
    mode_counts: Dict[str, int]
    scope_notice: PrivacyScopeNotice = Field(default_factory=PrivacyScopeNotice)
