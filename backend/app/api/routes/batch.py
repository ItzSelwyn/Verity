"""
api/routes/batch.py — FastAPI routes for Milestone 3.4 Batch Evaluation Module.
Supports CSV upload, preprocessing validation, asynchronous batch evaluation with
progress polling, aggregated statistics, item inspection, and CSV template export.
"""

import logging
from typing import Callable
from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.database import get_db, get_session_factory
from app.models.batch import BatchEvaluationItem, BatchEvaluationRun
from app.schemas.batch import (
    BatchEvaluationResponse,
    BatchItemDetail,
    BatchListResponse,
)
from app.services import batch_service, report_service
from app.services.orchestrator import EvaluationOrchestrator, get_evaluation_orchestrator

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/batch", tags=["Batch Evaluation"])

SAMPLE_CSV_TEMPLATE = """record_id,question,ai_response,reference_answer,source_document
TC-01,"What is the capital of France?","Paris is the capital and most populous city of France.","Paris is the official capital and most populous city of France.","France is a country in Western Europe whose capital is Paris."
TC-02,"What causes the Northern Lights and where are they most visible?","The Northern Lights are caused by solar wind particles colliding with gases in Earth's upper atmosphere.","The aurora borealis is caused by charged particles from solar wind interacting with Earth's magnetosphere and atmosphere, and is most visible in high-latitude polar regions near the Arctic Circle.",""
TC-03,"What is the capital of India?","The capital of India is Kerala.","New Delhi is the official capital of India, while Kerala is a state on the southwestern coast.",""
"""


@router.get(
    "/template",
    summary="Download Sample Batch CSV Template",
    response_class=Response,
)
def download_csv_template():
    """Returns a sample CSV file illustrating the supported batch input schema."""
    return Response(
        content=SAMPLE_CSV_TEMPLATE,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=verity_batch_template.csv"},
    )


@router.post(
    "/upload",
    response_model=BatchEvaluationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload CSV for Batch Evaluation",
    description="Validates and preprocesses a CSV of question-answer pairs, then runs multi-agent evaluation across valid records.",
)
async def upload_batch_csv(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    sync: bool = Query(default=False, description="Execute synchronously in request if true; background task if false."),
    db: Session = Depends(get_db),
    session_factory: Callable[[], Session] = Depends(get_session_factory),
    orchestrator: EvaluationOrchestrator = Depends(get_evaluation_orchestrator),
) -> BatchEvaluationResponse:
    """
    Accepts a CSV upload containing 'question', 'ai_response', optional 'reference_answer',
    optional 'source_document', and optional 'record_id'.
    """
    filename = file.filename or "upload.csv"
    if not filename.lower().endswith(".csv") and file.content_type not in (
        "text/csv",
        "application/vnd.ms-excel",
        "text/plain",
        "application/octet-stream",
        None,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .csv files are supported for batch evaluation.",
        )

    raw_bytes = await file.read()
    try:
        batch = batch_service.create_batch_run(db=db, filename=filename, raw_bytes=raw_bytes)
    except ValueError as val_err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(val_err),
        )

    if batch.valid_rows > 0:
        if sync:
            batch_service.process_batch_run(
                session_factory=session_factory,
                batch_id=batch.id,
                orchestrator=orchestrator,
            )
            db.refresh(batch)
        else:
            batch.status = "processing"
            db.commit()
            db.refresh(batch)
            background_tasks.add_task(
                batch_service.process_batch_run,
                session_factory,
                batch.id,
                orchestrator,
            )

    return batch_service.serialize_batch_response(batch)


@router.get(
    "/",
    response_model=BatchListResponse,
    summary="List Batch Evaluation Runs",
)
def list_batches(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> BatchListResponse:
    """Returns recent batch evaluation runs ordered newest first."""
    total = db.query(BatchEvaluationRun).count()
    rows = (
        db.query(BatchEvaluationRun)
        .order_by(BatchEvaluationRun.id.desc())
        .limit(limit)
        .all()
    )
    items = [batch_service.serialize_batch_list_item(r) for r in rows]
    return BatchListResponse(items=items, total=total)


@router.get(
    "/{batch_id}",
    response_model=BatchEvaluationResponse,
    summary="Get Batch Evaluation Status & Results",
)
def get_batch(
    batch_id: int,
    db: Session = Depends(get_db),
) -> BatchEvaluationResponse:
    """Returns live progress, aggregated statistics, validation errors, and row results for a batch."""
    batch = db.query(BatchEvaluationRun).filter(BatchEvaluationRun.id == batch_id).first()
    if not batch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Batch evaluation run #{batch_id} not found.",
        )
    return batch_service.serialize_batch_response(batch)


@router.get(
    "/{batch_id}/items/{item_id}",
    response_model=BatchItemDetail,
    summary="Inspect Detailed Result for a Batch Row",
)
def get_batch_item_detail(
    batch_id: int,
    item_id: int,
    db: Session = Depends(get_db),
) -> BatchItemDetail:
    """Returns complete multi-agent reasoning, evidence, hallucinations, and omissions for one batch record."""
    item = (
        db.query(BatchEvaluationItem)
        .filter(BatchEvaluationItem.batch_id == batch_id, BatchEvaluationItem.id == item_id)
        .first()
    )
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Batch item #{item_id} not found in batch #{batch_id}.",
        )
    return batch_service.serialize_batch_item_detail(item)


@router.get(
    "/{batch_id}/export/pdf",
    summary="Export Batch Evaluation Report as PDF",
    response_class=Response,
)
def export_batch_pdf(
    batch_id: int,
    db: Session = Depends(get_db),
):
    """Generates and streams a structured PDF evaluation report for a batch run."""
    try:
        pdf_bytes = report_service.generate_batch_pdf_report(db=db, batch_id=batch_id)
    except ValueError as val_err:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(val_err))
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename=verity_batch_{batch_id}_report.pdf"
        },
    )


@router.delete(
    "/{batch_id}",
    summary="Delete a Batch Evaluation Run and Linked Submissions",
)
def delete_batch(
    batch_id: int,
    db: Session = Depends(get_db),
):
    """Deletes a batch run along with its items and linked submission records."""
    deleted = batch_service.delete_batch_run(db=db, batch_id=batch_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Batch evaluation run #{batch_id} not found.",
        )
    return {"deleted": True, "batch_id": batch_id}
