"""
services/audit_service.py — Privacy-Preserving Safe Auditing Service.

Generates and queries structured audit trail entries containing only
non-sensitive metadata: unique audit_id, timestamp, action, redaction mode,
entity counts by type, SHA-256 payload hash, and exposure risk level.
Raw sensitive values are never persisted or returned.
"""

from __future__ import annotations

import json
import uuid
from typing import Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.models.audit import PrivacyAuditLog
from app.schemas.privacy import (
    ExposureRiskLevel,
    PrivacyAuditEntry,
    PrivacyAuditSummaryResponse,
)
from app.services.privacy_guard import PrivacyGuardScanOutput


def _generate_audit_id() -> str:
    return f"aud_{uuid.uuid4().hex[:16]}"


def _to_audit_entry(row: PrivacyAuditLog) -> PrivacyAuditEntry:
    try:
        entity_counts = json.loads(row.entity_counts_json) if row.entity_counts_json else {}
        if not isinstance(entity_counts, dict):
            entity_counts = {}
    except Exception:
        entity_counts = {}

    # Sanitize counts to ensure only str -> int are returned
    safe_counts: Dict[str, int] = {
        str(k): int(v) for k, v in entity_counts.items() if isinstance(v, (int, float))
    }

    try:
        risk = ExposureRiskLevel(row.exposure_risk_level)
    except ValueError:
        risk = ExposureRiskLevel.NONE

    return PrivacyAuditEntry(
        audit_id=row.audit_id,
        timestamp=row.timestamp,
        action=row.action,
        submission_id=row.submission_id,
        redaction_mode=row.redaction_mode,
        redaction_applied=bool(row.redaction_applied),
        total_entities_detected=int(row.total_entities_detected),
        entity_counts=safe_counts,
        payload_sha256=row.payload_sha256,
        exposure_risk_level=risk,
        summary_status=row.summary_status,
        processing_scope=row.processing_scope,
    )


def record_audit_entry(
    db: Session,
    scan_output: PrivacyGuardScanOutput,
    action: str = "privacy_scan",
    submission_id: Optional[int] = None,
) -> PrivacyAuditEntry:
    """Persist a privacy-preserving audit log entry from a PrivacyGuardScanOutput."""
    safe_counts = {str(k): int(v) for k, v in scan_output.entity_counts.items()}

    row = PrivacyAuditLog(
        audit_id=_generate_audit_id(),
        action=action[:64],
        submission_id=submission_id,
        redaction_mode=scan_output.mode.value,
        redaction_applied=scan_output.redaction_applied,
        total_entities_detected=scan_output.total_entities_detected,
        entity_counts_json=json.dumps(safe_counts, sort_keys=True),
        payload_sha256=scan_output.payload_sha256,
        exposure_risk_level=scan_output.exposure_risk_level.value,
        summary_status=scan_output.summary_status[:255],
        processing_scope="local_regex_sha256",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _to_audit_entry(row)


def list_audit_entries(
    db: Session,
    limit: int = 25,
    offset: int = 0,
    action: Optional[str] = None,
    risk_level: Optional[str] = None,
) -> Tuple[List[PrivacyAuditEntry], int]:
    """List safe audit entries newest-first with optional action and risk_level filters."""
    query = db.query(PrivacyAuditLog)
    if action:
        query = query.filter(PrivacyAuditLog.action == action)
    if risk_level:
        query = query.filter(PrivacyAuditLog.exposure_risk_level == risk_level)

    total = query.count()
    rows = (
        query.order_by(PrivacyAuditLog.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [_to_audit_entry(row) for row in rows], total


def get_audit_entry(db: Session, audit_id: str) -> Optional[PrivacyAuditEntry]:
    """Fetch a single safe audit entry by its unique audit_id."""
    row = (
        db.query(PrivacyAuditLog)
        .filter(PrivacyAuditLog.audit_id == audit_id)
        .first()
    )
    return _to_audit_entry(row) if row else None


def get_audit_entry_for_submission(
    db: Session, submission_id: int
) -> Optional[PrivacyAuditEntry]:
    """Fetch the latest safe audit entry associated with an evaluation submission."""
    row = (
        db.query(PrivacyAuditLog)
        .filter(PrivacyAuditLog.submission_id == submission_id)
        .order_by(PrivacyAuditLog.id.desc())
        .first()
    )
    return _to_audit_entry(row) if row else None


def get_audit_summary(db: Session) -> PrivacyAuditSummaryResponse:
    """Compute aggregate safe auditing metrics across all recorded entries."""
    rows = db.query(PrivacyAuditLog).all()
    total_audits = len(rows)
    redacted_audits = 0
    clean_audits = 0
    total_entities_redacted = 0
    entity_counts_by_type: Dict[str, int] = {}
    risk_level_counts: Dict[str, int] = {}
    mode_counts: Dict[str, int] = {}

    for row in rows:
        if row.redaction_applied:
            redacted_audits += 1
        else:
            clean_audits += 1
        total_entities_redacted += int(row.total_entities_detected or 0)

        risk_key = row.exposure_risk_level or "none"
        risk_level_counts[risk_key] = risk_level_counts.get(risk_key, 0) + 1

        mode_key = row.redaction_mode or "placeholder"
        mode_counts[mode_key] = mode_counts.get(mode_key, 0) + 1

        try:
            counts = json.loads(row.entity_counts_json) if row.entity_counts_json else {}
            if isinstance(counts, dict):
                for k, v in counts.items():
                    entity_counts_by_type[str(k)] = entity_counts_by_type.get(str(k), 0) + int(v)
        except Exception:
            pass

    return PrivacyAuditSummaryResponse(
        total_audits=total_audits,
        redacted_audits=redacted_audits,
        clean_audits=clean_audits,
        total_entities_redacted=total_entities_redacted,
        entity_counts_by_type=entity_counts_by_type,
        risk_level_counts=risk_level_counts,
        mode_counts=mode_counts,
    )
