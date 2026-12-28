"""
api/routes/privacy.py — FastAPI routes for Privacy Guard & Safe Auditing.
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.privacy import (
    PrivacyAuditEntry,
    PrivacyAuditListResponse,
    PrivacyAuditSummaryResponse,
    PrivacyScanRequest,
    PrivacyScanResponse,
)
from app.services import audit_service, privacy_guard

router = APIRouter(prefix="/privacy", tags=["Privacy Guard & Safe Auditing"])


@router.post(
    "/scan",
    response_model=PrivacyScanResponse,
    status_code=status.HTTP_200_OK,
    summary="Scan and redact sensitive data locally",
)
def scan_text(
    request: PrivacyScanRequest,
    db: Session = Depends(get_db),
) -> PrivacyScanResponse:
    """
    Scan input text locally for PII, financial/gov IDs, API keys, and custom
    patterns, returning the redacted text and optionally recording a safe audit entry.
    """
    try:
        scan_output = privacy_guard.scan_and_redact(
            text=request.text,
            mode=request.mode,
            custom_patterns=request.custom_patterns,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )

    audit_id: Optional[str] = None
    if request.record_audit:
        audit_entry = audit_service.record_audit_entry(
            db=db,
            scan_output=scan_output,
            action=request.action or "privacy_scan",
        )
        audit_id = audit_entry.audit_id

    return PrivacyScanResponse(
        redacted_text=scan_output.redacted_text,
        redaction_applied=scan_output.redaction_applied,
        mode=scan_output.mode,
        total_entities_detected=scan_output.total_entities_detected,
        entity_counts=scan_output.entity_counts,
        exposure_risk_level=scan_output.exposure_risk_level,
        payload_sha256=scan_output.payload_sha256,
        summary_status=scan_output.summary_status,
        audit_id=audit_id,
    )


@router.get(
    "/audits/summary",
    response_model=PrivacyAuditSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Get safe auditing summary metrics",
)
def get_audits_summary(
    db: Session = Depends(get_db),
) -> PrivacyAuditSummaryResponse:
    """Return aggregate privacy-preserving audit metrics without raw payloads."""
    return audit_service.get_audit_summary(db)


@router.get(
    "/audits",
    response_model=PrivacyAuditListResponse,
    status_code=status.HTTP_200_OK,
    summary="List privacy-preserving audit logs",
)
def list_audits(
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    action: Optional[str] = Query(default=None),
    risk_level: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> PrivacyAuditListResponse:
    """List structured safe audit logs (newest first). Never returns raw secrets."""
    items, total = audit_service.list_audit_entries(
        db=db,
        limit=limit,
        offset=offset,
        action=action,
        risk_level=risk_level,
    )
    return PrivacyAuditListResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/audits/{audit_id}",
    response_model=PrivacyAuditEntry,
    status_code=status.HTTP_200_OK,
    summary="Get a single safe audit entry",
)
def get_audit(
    audit_id: str,
    db: Session = Depends(get_db),
) -> PrivacyAuditEntry:
    """Fetch a single privacy-preserving audit entry by audit_id."""
    entry = audit_service.get_audit_entry(db=db, audit_id=audit_id)
    if entry is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Audit entry '{audit_id}' not found.",
        )
    return entry
