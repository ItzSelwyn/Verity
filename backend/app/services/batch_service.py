"""
batch_service.py — CSV parsing, validation, preprocessing, orchestrated batch
execution, progress tracking, and aggregated statistics for Milestone 3.4.
"""

import csv
import io
import json
import logging
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.models.batch import BatchEvaluationItem, BatchEvaluationRun
from app.models.evaluation import EvaluationSubmission
from app.schemas.batch import (
    BatchAggregatedStats,
    BatchEvaluationResponse,
    BatchItemDetail,
    BatchItemStatus,
    BatchItemSummary,
    BatchListItem,
    BatchStatus,
    BatchValidationErrorItem,
)
from app.schemas.judge import OrchestratedEvaluationResult
from app.services.orchestrator import EvaluationOrchestrator, get_evaluation_orchestrator

logger = logging.getLogger(__name__)

MAX_BATCH_ROWS = 500

# Canonical field -> accepted CSV header aliases (normalized lowercase with underscores)
HEADER_ALIASES: Dict[str, Tuple[str, ...]] = {
    "record_identifier": ("record_identifier", "record_id", "id", "identifier", "case_id", "row_id"),
    "question": ("question", "prompt", "query", "input_question"),
    "ai_response": ("ai_response", "response", "answer", "candidate_response", "ai_answer", "model_response", "output"),
    "reference_answer": ("reference_answer", "reference", "ground_truth", "expected_answer", "verified_truth"),
    "source_document": ("source_document", "source", "source_information", "source_info", "context", "passage"),
}


def _normalize_header(header: str) -> str:
    return "_".join(header.strip().lower().replace("-", " ").split())


def _resolve_column_mapping(fieldnames: List[str]) -> Dict[str, str]:
    """Maps canonical field names to actual CSV column header names."""
    normalized_to_raw = {_normalize_header(h): h for h in fieldnames if h is not None and h.strip()}
    mapping: Dict[str, str] = {}
    for canonical, aliases in HEADER_ALIASES.items():
        for alias in aliases:
            if alias in normalized_to_raw:
                mapping[canonical] = normalized_to_raw[alias]
                break
    return mapping


def parse_and_validate_csv(
    raw_bytes: bytes,
) -> Tuple[List[Dict[str, Any]], List[BatchValidationErrorItem]]:
    """
    Decodes, parses, preprocesses, and validates a CSV upload.
    Returns (parsed_row_records, validation_errors).
    Raises ValueError only on fatal structural issues (empty file, missing required headers).
    Individual row errors are returned cleanly inside parsed_row_records + validation_errors
    so bad rows never abort valid records in the batch.
    """
    if not raw_bytes or not raw_bytes.strip():
        raise ValueError("Uploaded CSV file is empty.")

    text: Optional[str] = None
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            text = raw_bytes.decode(encoding)
            break
        except UnicodeDecodeError:
            continue

    if text is None or not text.strip():
        raise ValueError("Could not decode CSV file as readable UTF-8 or Latin-1 text.")

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("CSV file contains no header row.")

    col_map = _resolve_column_mapping(list(reader.fieldnames))
    missing_cols = [req for req in ("question", "ai_response") if req not in col_map]
    if missing_cols:
        raise ValueError(
            f"CSV is missing required column(s): {', '.join(missing_cols)}. "
            "Required headers: 'question', 'ai_response' (optional: 'reference_answer', 'source_document', 'record_id')."
        )

    records: List[Dict[str, Any]] = []
    validation_errors: List[BatchValidationErrorItem] = []

    for row_num, raw_row in enumerate(reader, start=1):
        if row_num > MAX_BATCH_ROWS:
            raise ValueError(f"Batch exceeds maximum allowed limit of {MAX_BATCH_ROWS} rows.")

        # Skip completely blank trailing lines
        if all((v is None or not str(v).strip()) for v in raw_row.values()):
            continue

        def _get_val(canonical: str) -> str:
            raw_key = col_map.get(canonical)
            if not raw_key:
                return ""
            val = raw_row.get(raw_key)
            return str(val).strip() if val is not None else ""

        rec_id = _get_val("record_identifier") or f"ROW-{row_num}"
        question = _get_val("question")
        ai_response = _get_val("ai_response")
        reference_answer = _get_val("reference_answer") or None
        source_document = _get_val("source_document") or None

        row_errors: List[Tuple[str, str]] = []
        if not question:
            row_errors.append(("question", "Question is empty or missing."))
        elif len(question) < 5:
            row_errors.append(("question", f"Question is too short ({len(question)} chars; minimum 5)."))
        elif len(question) > 5000:
            row_errors.append(("question", f"Question exceeds 5000 characters ({len(question)})."))

        if not ai_response:
            row_errors.append(("ai_response", "AI response is empty or missing."))
        elif len(ai_response) < 5:
            row_errors.append(("ai_response", f"AI response is too short ({len(ai_response)} chars; minimum 5)."))
        elif len(ai_response) > 20000:
            row_errors.append(("ai_response", f"AI response exceeds 20000 characters ({len(ai_response)})."))

        if reference_answer and len(reference_answer) > 10000:
            row_errors.append(("reference_answer", "Reference answer exceeds 10000 characters."))
        if source_document and len(source_document) > 50000:
            row_errors.append(("source_document", "Source document exceeds 50000 characters."))

        if row_errors:
            for field_name, msg in row_errors:
                validation_errors.append(
                    BatchValidationErrorItem(
                        row_index=row_num,
                        record_identifier=rec_id,
                        field=field_name,
                        error=msg,
                    )
                )
            records.append(
                {
                    "row_index": row_num,
                    "record_identifier": rec_id[:120],
                    "question": question,
                    "ai_response": ai_response,
                    "reference_answer": reference_answer,
                    "source_document": source_document,
                    "valid": False,
                    "error_message": "; ".join(msg for _, msg in row_errors),
                }
            )
        else:
            records.append(
                {
                    "row_index": row_num,
                    "record_identifier": rec_id[:120],
                    "question": question,
                    "ai_response": ai_response,
                    "reference_answer": reference_answer,
                    "source_document": source_document,
                    "valid": True,
                    "error_message": None,
                }
            )

    if not records:
        raise ValueError("CSV contains headers but zero data rows.")

    return records, validation_errors


def create_batch_run(
    db: Session,
    filename: str,
    raw_bytes: bytes,
) -> BatchEvaluationRun:
    """
    Parses CSV bytes, validates rows, persists a BatchEvaluationRun and its BatchEvaluationItems.
    """
    records, validation_errors = parse_and_validate_csv(raw_bytes)
    valid_count = sum(1 for r in records if r["valid"])
    invalid_count = len(records) - valid_count

    initial_status = (
        BatchStatus.PENDING.value
        if valid_count > 0
        else BatchStatus.COMPLETED_WITH_ERRORS.value
    )

    batch = BatchEvaluationRun(
        filename=filename or "batch_upload.csv",
        status=initial_status,
        total_rows=len(records),
        valid_rows=valid_count,
        invalid_rows=invalid_count,
        processed_rows=0,
        failed_rows=0,
        validation_errors_json=json.dumps([e.model_dump() for e in validation_errors]),
        completed_at=(
            datetime.now(timezone.utc).replace(tzinfo=None)
            if valid_count == 0
            else None
        ),
    )
    db.add(batch)
    db.flush()

    for rec in records:
        item = BatchEvaluationItem(
            batch_id=batch.id,
            row_index=rec["row_index"],
            record_identifier=rec["record_identifier"],
            question=rec["question"],
            ai_response=rec["ai_response"],
            reference_answer=rec["reference_answer"],
            source_document=rec["source_document"],
            status=BatchItemStatus.PENDING.value if rec["valid"] else BatchItemStatus.INVALID.value,
            error_message=rec["error_message"],
        )
        db.add(item)

    db.commit()
    db.refresh(batch)

    # Populate initial stats immediately if zero valid rows
    if valid_count == 0:
        stats = compute_batch_stats(batch)
        batch.summary_stats_json = stats.model_dump_json()
        db.commit()
        db.refresh(batch)

    return batch


def compute_batch_stats(batch: BatchEvaluationRun) -> BatchAggregatedStats:
    """Computes aggregated batch statistics across completed and failed items."""
    completed_items = [
        it for it in batch.items if it.status == BatchItemStatus.COMPLETED.value
    ]

    def _avg(values: List[Optional[float]]) -> Optional[float]:
        nums = [v for v in values if v is not None]
        if not nums:
            return None
        return round(sum(nums) / len(nums), 2)

    pass_cnt = sum(1 for it in completed_items if it.verdict_label == "Pass")
    needs_cnt = sum(1 for it in completed_items if it.verdict_label == "Needs Improvement")
    fail_cnt = sum(1 for it in completed_items if it.verdict_label == "Fail")
    hal_cnt = sum(1 for it in completed_items if it.hallucination_detected is True)
    hal_freq = round((hal_cnt / len(completed_items)) * 100.0, 2) if completed_items else 0.0

    return BatchAggregatedStats(
        total_rows=batch.total_rows,
        valid_rows=batch.valid_rows,
        invalid_rows=batch.invalid_rows,
        processed_rows=batch.processed_rows,
        completed_rows=len(completed_items),
        failed_rows=batch.failed_rows,
        average_relevance_score=_avg([it.relevance_score for it in completed_items]),
        average_accuracy_score=_avg([it.accuracy_score for it in completed_items]),
        average_hallucination_score=_avg([it.hallucination_score for it in completed_items]),
        average_completeness_score=_avg([it.completeness_score for it in completed_items]),
        average_overall_score=_avg([it.overall_score for it in completed_items]),
        pass_count=pass_cnt,
        needs_improvement_count=needs_cnt,
        fail_count=fail_cnt,
        hallucination_detected_count=hal_cnt,
        hallucination_frequency_pct=hal_freq,
    )


def process_batch_run(
    session_factory: Callable[[], Session],
    batch_id: int,
    orchestrator: Optional[EvaluationOrchestrator] = None,
) -> None:
    """
    Executes orchestrated multi-agent evaluation for every valid row in a batch.
    Handles per-record exceptions gracefully without aborting remaining items,
    and persists progress + stats incrementally for live frontend polling.
    """
    orch = orchestrator or get_evaluation_orchestrator()
    db = session_factory()
    try:
        batch = db.query(BatchEvaluationRun).filter(BatchEvaluationRun.id == batch_id).first()
        if not batch:
            logger.error(f"Batch run #{batch_id} not found for processing.")
            return

        if batch.valid_rows == 0:
            stats = compute_batch_stats(batch)
            batch.summary_stats_json = stats.model_dump_json()
            batch.status = BatchStatus.COMPLETED_WITH_ERRORS.value
            batch.completed_at = datetime.now(timezone.utc).replace(tzinfo=None)
            db.commit()
            return

        batch.status = BatchStatus.PROCESSING.value
        db.commit()

        pending_ids = [
            it.id for it in batch.items if it.status == BatchItemStatus.PENDING.value
        ]

        for item_id in pending_ids:
            item = db.query(BatchEvaluationItem).filter(BatchEvaluationItem.id == item_id).first()
            if not item:
                continue

            item.status = BatchItemStatus.PROCESSING.value
            db.commit()

            try:
                submission = EvaluationSubmission(
                    question=item.question,
                    ai_response=item.ai_response,
                    reference_answer=item.reference_answer,
                    source_document=item.source_document,
                    status="pending",
                )
                db.add(submission)
                db.commit()
                db.refresh(submission)

                result = orch.evaluate_submission(db=db, submission_id=submission.id)

                item.submission_id = submission.id
                item.relevance_score = result.relevance.score if result.relevance else None
                item.accuracy_score = result.accuracy.score if result.accuracy else None
                item.hallucination_score = result.hallucination.score if result.hallucination else None
                item.completeness_score = result.completeness.score if result.completeness else None
                item.overall_score = result.overall_score
                item.verdict_label = (
                    result.verdict_details.verdict.value
                    if result.verdict_details
                    else None
                )
                item.hallucination_detected = (
                    result.hallucination.hallucination_detected
                    if result.hallucination
                    else False
                )
                item.evaluation_result_json = result.model_dump_json()
                item.status = BatchItemStatus.COMPLETED.value
            except Exception as item_err:
                logger.warning(
                    f"Batch #{batch_id} item #{item_id} failed during evaluation: {item_err}"
                )
                db.rollback()
                item = db.query(BatchEvaluationItem).filter(BatchEvaluationItem.id == item_id).first()
                batch = db.query(BatchEvaluationRun).filter(BatchEvaluationRun.id == batch_id).first()
                if item:
                    item.status = BatchItemStatus.FAILED.value
                    item.error_message = str(item_err)
                if batch:
                    batch.failed_rows += 1

            batch = db.query(BatchEvaluationRun).filter(BatchEvaluationRun.id == batch_id).first()
            if batch:
                batch.processed_rows += 1
                stats = compute_batch_stats(batch)
                batch.summary_stats_json = stats.model_dump_json()
                db.commit()

        batch = db.query(BatchEvaluationRun).filter(BatchEvaluationRun.id == batch_id).first()
        if batch:
            final_stats = compute_batch_stats(batch)
            batch.summary_stats_json = final_stats.model_dump_json()
            if final_stats.completed_rows == 0 and batch.valid_rows > 0:
                batch.status = BatchStatus.FAILED.value
            elif batch.failed_rows > 0 or batch.invalid_rows > 0:
                batch.status = BatchStatus.COMPLETED_WITH_ERRORS.value
            else:
                batch.status = BatchStatus.COMPLETED.value
            batch.completed_at = datetime.now(timezone.utc).replace(tzinfo=None)
            db.commit()

    except Exception as fatal_err:
        logger.error(f"Fatal batch error in batch #{batch_id}: {fatal_err}", exc_info=True)
        try:
            batch = db.query(BatchEvaluationRun).filter(BatchEvaluationRun.id == batch_id).first()
            if batch:
                batch.status = BatchStatus.FAILED.value
                db.commit()
        except Exception:
            pass
    finally:
        db.close()


def serialize_batch_response(batch: BatchEvaluationRun) -> BatchEvaluationResponse:
    """Converts ORM BatchEvaluationRun into Pydantic BatchEvaluationResponse."""
    stats = (
        BatchAggregatedStats.model_validate_json(batch.summary_stats_json)
        if batch.summary_stats_json
        else compute_batch_stats(batch)
    )
    validation_errors: List[BatchValidationErrorItem] = []
    if batch.validation_errors_json:
        raw_errs = json.loads(batch.validation_errors_json)
        validation_errors = [BatchValidationErrorItem(**e) for e in raw_errs]

    progress = (
        round((batch.processed_rows / batch.valid_rows) * 100.0, 1)
        if batch.valid_rows > 0
        else 100.0
    )

    items = [BatchItemSummary.model_validate(it) for it in batch.items]

    return BatchEvaluationResponse(
        id=batch.id,
        filename=batch.filename,
        status=batch.status,
        total_rows=batch.total_rows,
        valid_rows=batch.valid_rows,
        invalid_rows=batch.invalid_rows,
        processed_rows=batch.processed_rows,
        failed_rows=batch.failed_rows,
        progress_percent=min(100.0, progress),
        stats=stats,
        validation_errors=validation_errors,
        items=items,
        created_at=batch.created_at,
        completed_at=batch.completed_at,
    )


def serialize_batch_list_item(batch: BatchEvaluationRun) -> BatchListItem:
    """Converts ORM BatchEvaluationRun into compact list item."""
    stats = (
        BatchAggregatedStats.model_validate_json(batch.summary_stats_json)
        if batch.summary_stats_json
        else None
    )
    progress = (
        round((batch.processed_rows / batch.valid_rows) * 100.0, 1)
        if batch.valid_rows > 0
        else 100.0
    )
    return BatchListItem(
        id=batch.id,
        filename=batch.filename,
        status=batch.status,
        total_rows=batch.total_rows,
        valid_rows=batch.valid_rows,
        invalid_rows=batch.invalid_rows,
        processed_rows=batch.processed_rows,
        failed_rows=batch.failed_rows,
        progress_percent=min(100.0, progress),
        stats=stats,
        created_at=batch.created_at,
        completed_at=batch.completed_at,
    )


def serialize_batch_item_detail(item: BatchEvaluationItem) -> BatchItemDetail:
    """Converts ORM BatchEvaluationItem into BatchItemDetail including parsed evaluation result."""
    eval_res = (
        OrchestratedEvaluationResult.model_validate_json(item.evaluation_result_json)
        if item.evaluation_result_json
        else None
    )
    summary = BatchItemSummary.model_validate(item)
    return BatchItemDetail(
        **summary.model_dump(),
        evaluation_result=eval_res,
    )


def delete_batch_run(db: Session, batch_id: int) -> bool:
    """
    Deletes a batch evaluation run, its batch items, and any EvaluationSubmission
    rows created for items in that batch.
    """
    batch = db.query(BatchEvaluationRun).filter(BatchEvaluationRun.id == batch_id).first()
    if batch is None:
        return False

    linked_sub_ids = [
        it.submission_id for it in batch.items if it.submission_id is not None
    ]
    db.delete(batch)
    db.flush()

    if linked_sub_ids:
        db.query(EvaluationSubmission).filter(
            EvaluationSubmission.id.in_(linked_sub_ids)
        ).delete(synchronize_session=False)

    db.commit()
    return True
