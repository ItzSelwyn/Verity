"""
models/batch.py — SQLAlchemy ORM models for Milestone 3.4 Batch Evaluation runs and items.
"""

from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.core.database import Base


class BatchEvaluationRun(Base):
    """
    Represents a CSV batch evaluation job and stores progress and aggregated stats.
    """

    __tablename__ = "batch_evaluation_runs"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    filename = Column(String(255), nullable=False)
    status = Column(String(30), nullable=False, default="pending")

    total_rows = Column(Integer, nullable=False, default=0)
    valid_rows = Column(Integer, nullable=False, default=0)
    invalid_rows = Column(Integer, nullable=False, default=0)
    processed_rows = Column(Integer, nullable=False, default=0)
    failed_rows = Column(Integer, nullable=False, default=0)

    summary_stats_json = Column(Text, nullable=True)
    validation_errors_json = Column(Text, nullable=True)

    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )
    completed_at = Column(DateTime, nullable=True)

    items = relationship(
        "BatchEvaluationItem",
        back_populates="batch",
        cascade="all, delete-orphan",
        order_by="BatchEvaluationItem.row_index",
    )


class BatchEvaluationItem(Base):
    """
    Represents a single row parsed from a batch CSV upload and its evaluation metrics.
    """

    __tablename__ = "batch_evaluation_items"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    batch_id = Column(
        Integer,
        ForeignKey("batch_evaluation_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    row_index = Column(Integer, nullable=False)
    record_identifier = Column(String(120), nullable=False)

    submission_id = Column(
        Integer,
        ForeignKey("evaluation_submissions.id", ondelete="SET NULL"),
        nullable=True,
    )

    question = Column(Text, nullable=False, default="")
    ai_response = Column(Text, nullable=False, default="")
    reference_answer = Column(Text, nullable=True)
    source_document = Column(Text, nullable=True)

    status = Column(String(20), nullable=False, default="pending")
    error_message = Column(Text, nullable=True)

    relevance_score = Column(Float, nullable=True)
    accuracy_score = Column(Float, nullable=True)
    hallucination_score = Column(Float, nullable=True)
    completeness_score = Column(Float, nullable=True)
    overall_score = Column(Float, nullable=True)
    verdict_label = Column(String(30), nullable=True)
    hallucination_detected = Column(Boolean, nullable=True)

    evaluation_result_json = Column(Text, nullable=True)

    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )

    batch = relationship("BatchEvaluationRun", back_populates="items")
