"""
models/audit.py — SQLAlchemy ORM model for Privacy-Preserving Safe Auditing.

Stores structured audit trail metadata without ever persisting raw sensitive
values or unredacted user payloads.
"""

from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, Integer, String, Text

from app.core.database import Base


class PrivacyAuditLog(Base):
    """
    Privacy-preserving audit log entry.

    Only stores aggregate entity counts, redaction mode, SHA-256 payload digest,
    exposure risk level, and safe status summaries — never raw PII or secrets.
    """

    __tablename__ = "privacy_audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    audit_id = Column(String(64), unique=True, nullable=False, index=True)
    timestamp = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        index=True,
    )
    action = Column(String(64), nullable=False, index=True)
    submission_id = Column(Integer, nullable=True, index=True)
    redaction_mode = Column(String(32), nullable=False, default="placeholder")
    redaction_applied = Column(Boolean, nullable=False, default=False)
    total_entities_detected = Column(Integer, nullable=False, default=0)
    entity_counts_json = Column(Text, nullable=False, default="{}")
    payload_sha256 = Column(String(64), nullable=False)
    exposure_risk_level = Column(String(20), nullable=False, default="none")
    summary_status = Column(String(255), nullable=False)
    processing_scope = Column(String(64), nullable=False, default="local_regex_sha256")

    def __repr__(self) -> str:
        return (
            f"<PrivacyAuditLog audit_id={self.audit_id!r} action={self.action!r} "
            f"risk={self.exposure_risk_level!r}>"
        )
