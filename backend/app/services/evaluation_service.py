"""
services/evaluation_service.py — Business logic for evaluation submissions.

This service layer sits between the route handlers and the database. Keeping
database access here (rather than directly in routes) makes the code easier
to test and to extend when new features are added.
"""

from typing import Optional, Tuple, List

from sqlalchemy.orm import Session

from app.models.batch import BatchEvaluationItem, BatchEvaluationRun
from app.models.evaluation import EvaluationSubmission
from app.schemas.evaluation import EvaluationSubmitRequest, EvaluationListItem
from app.schemas.privacy import ExposureRiskLevel
from app.services import audit_service, privacy_guard
from app.services.privacy_guard import PrivacyGuardScanOutput, compute_exposure_risk, sha256_digest


def create_evaluation(
    db: Session, request: EvaluationSubmitRequest
) -> EvaluationSubmission:
    """
    Persist a new evaluation submission to the database.

    Parameters
    ----------
    db      : Active SQLAlchemy session (provided by FastAPI dependency).
    request : Validated request data from the client.

    Returns
    -------
    The newly created EvaluationSubmission ORM instance with its assigned ID.
    """
    question = request.question
    ai_response = request.ai_response
    reference_answer = request.reference_answer
    source_document = request.source_document
    combined_scan: Optional[PrivacyGuardScanOutput] = None

    if request.privacy_guard_enabled:
        combined_raw_parts = [question, ai_response]
        if reference_answer:
            combined_raw_parts.append(reference_answer)
        if source_document:
            combined_raw_parts.append(source_document)
        payload_hash = sha256_digest("\n---\n".join(combined_raw_parts))

        q_scan = privacy_guard.scan_and_redact(question, mode=request.redaction_mode, custom_patterns=request.custom_patterns)
        a_scan = privacy_guard.scan_and_redact(ai_response, mode=request.redaction_mode, custom_patterns=request.custom_patterns)
        ref_scan = (
            privacy_guard.scan_and_redact(reference_answer, mode=request.redaction_mode, custom_patterns=request.custom_patterns)
            if reference_answer
            else None
        )
        src_scan = (
            privacy_guard.scan_and_redact(source_document, mode=request.redaction_mode, custom_patterns=request.custom_patterns)
            if source_document
            else None
        )

        question = q_scan.redacted_text
        ai_response = a_scan.redacted_text
        if ref_scan is not None:
            reference_answer = ref_scan.redacted_text
        if src_scan is not None:
            source_document = src_scan.redacted_text

        merged_counts: dict[str, int] = {}
        for scan in (q_scan, a_scan, ref_scan, src_scan):
            if scan is None:
                continue
            for k, v in scan.entity_counts.items():
                merged_counts[k] = merged_counts.get(k, 0) + v

        total_detected = sum(merged_counts.values())
        risk: ExposureRiskLevel = compute_exposure_risk(merged_counts)
        redaction_applied = total_detected > 0
        summary_status = (
            f"Redacted {total_detected} sensitive entit{'y' if total_detected == 1 else 'ies'} locally ({request.redaction_mode.value} mode)"
            if redaction_applied
            else "No sensitive entities detected locally"
        )
        combined_scan = PrivacyGuardScanOutput(
            redacted_text="",
            redaction_applied=redaction_applied,
            mode=request.redaction_mode,
            total_entities_detected=total_detected,
            entity_counts=merged_counts,
            exposure_risk_level=risk,
            payload_sha256=payload_hash,
            summary_status=summary_status,
        )

    submission = EvaluationSubmission(
        question=question,
        ai_response=ai_response,
        reference_answer=reference_answer,
        source_document=source_document,
        # status defaults to "pending" at the ORM level, but we set it
        # explicitly here to make the intent clear when reading this code.
        status="pending",
    )
    db.add(submission)
    db.commit()
    db.refresh(submission)  # Reload from DB so `id` and `created_at` are populated

    if combined_scan is not None:
        audit_entry = audit_service.record_audit_entry(
            db=db,
            scan_output=combined_scan,
            action="evaluation_redacted" if combined_scan.redaction_applied else "evaluation_scanned_clean",
            submission_id=submission.id,
        )
        setattr(submission, "privacy_audit", audit_entry)

    return submission


def get_evaluation(
    db: Session, submission_id: int
) -> Optional[EvaluationSubmission]:
    """
    Retrieve a single evaluation submission by its primary key.

    Parameters
    ----------
    db            : Active SQLAlchemy session.
    submission_id : The integer ID of the submission to look up.

    Returns
    -------
    The EvaluationSubmission if found, or None if no record matches.
    """
    submission = (
        db.query(EvaluationSubmission)
        .filter(EvaluationSubmission.id == submission_id)
        .first()
    )
    if submission is not None:
        audit_entry = audit_service.get_audit_entry_for_submission(db, submission_id)
        if audit_entry is not None:
            setattr(submission, "privacy_audit", audit_entry)
    return submission


def list_evaluations(
    db: Session, page: int, page_size: int
) -> Tuple[List[EvaluationListItem], int]:
    """
    Return a paginated list of evaluation submissions, newest first.

    The question is truncated to 100 characters so list responses stay compact.
    Pagination is 1-indexed (page=1 is the first page).

    Parameters
    ----------
    db        : Active SQLAlchemy session.
    page      : Page number to retrieve (must be ≥ 1).
    page_size : Number of records per page (1–100).

    Returns
    -------
    A tuple of:
      - List of EvaluationListItem (may be empty if the page is beyond the data)
      - Total count of all submissions in the database
    """
    # Count ALL records so the client knows how many pages exist
    total = db.query(EvaluationSubmission).count()

    # Calculate how many rows to skip for the requested page
    offset = (page - 1) * page_size

    rows = (
        db.query(EvaluationSubmission)
        .order_by(EvaluationSubmission.id.desc())  # Newest first
        .offset(offset)
        .limit(page_size)
        .all()
    )

    row_ids = [r.id for r in rows]
    batch_meta_by_sub: dict[int, tuple[int, str, str]] = {}
    if row_ids:
        linked = (
            db.query(
                BatchEvaluationItem.submission_id,
                BatchEvaluationItem.batch_id,
                BatchEvaluationItem.record_identifier,
                BatchEvaluationRun.filename,
            )
            .join(BatchEvaluationRun, BatchEvaluationItem.batch_id == BatchEvaluationRun.id)
            .filter(BatchEvaluationItem.submission_id.in_(row_ids))
            .all()
        )
        for sub_id, b_id, rec_id, fname in linked:
            if sub_id is not None:
                batch_meta_by_sub[sub_id] = (b_id, fname, rec_id)

    # Build lightweight list items, truncating the question preview
    items = [
        EvaluationListItem(
            id=row.id,
            question=row.question[:100],  # Truncate to 100 chars
            status=row.status,
            created_at=row.created_at,
            batch_id=batch_meta_by_sub[row.id][0] if row.id in batch_meta_by_sub else None,
            batch_filename=batch_meta_by_sub[row.id][1] if row.id in batch_meta_by_sub else None,
            record_identifier=batch_meta_by_sub[row.id][2] if row.id in batch_meta_by_sub else None,
        )
        for row in rows
    ]

    return items, total


def delete_evaluation(db: Session, submission_id: int) -> bool:
    """
    Delete an evaluation submission by ID, safely unlinking any referencing batch item.
    Returns True if deleted, False if not found.
    """
    submission = (
        db.query(EvaluationSubmission)
        .filter(EvaluationSubmission.id == submission_id)
        .first()
    )
    if submission is None:
        return False

    db.query(BatchEvaluationItem).filter(
        BatchEvaluationItem.submission_id == submission_id
    ).update({"submission_id": None}, synchronize_session=False)

    db.delete(submission)
    db.commit()
    return True
