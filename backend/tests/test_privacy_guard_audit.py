"""
tests/test_privacy_guard_audit.py — Unit and integration tests for Privacy Guard & Safe Auditing.
"""

import json
import sys
import types
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

try:
    import chromadb  # noqa: F401
except ImportError:
    import importlib.machinery
    _mock_chromadb = types.ModuleType("chromadb")
    _mock_chromadb.__spec__ = importlib.machinery.ModuleSpec("chromadb", None)
    _mock_chromadb.PersistentClient = lambda *a, **kw: None
    _mock_config = types.ModuleType("chromadb.config")
    _mock_config.__spec__ = importlib.machinery.ModuleSpec("chromadb.config", None)
    _mock_config.Settings = lambda *a, **kw: None
    _mock_chromadb.config = _mock_config
    sys.modules["chromadb"] = _mock_chromadb
    sys.modules["chromadb.config"] = _mock_config

from app.core.database import Base, get_db
from app.main import app
from app.models.audit import PrivacyAuditLog
from app.models.evaluation import EvaluationSubmission
from app.schemas.privacy import CustomPatternRule, ExposureRiskLevel, RedactionMode
from app.services.privacy_guard import scan_and_redact, sha256_digest


@pytest.fixture()
def test_session_factory():
    test_engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=test_engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    return TestingSessionLocal


@pytest.fixture()
def client(test_session_factory):
    def override_get_db():
        db = test_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Unit tests: Detection & Redaction Modes
# ---------------------------------------------------------------------------

def test_detects_all_supported_sensitive_categories_placeholder():
    raw_email = "john.doe@example.com"
    raw_phone = "+1-555-867-5309"
    raw_ssn = "123-45-6789"
    raw_card = "4532015112830366"  # Valid Luhn test Visa
    raw_key = "sk-proj-abc123def456ghi789jkl012"
    raw_custom = "EMP-99881"

    sample = (
        f"Contact {raw_email} or {raw_phone}. "
        f"SSN: {raw_ssn}, Card: {raw_card}, "
        f"Key: {raw_key}, Employee: {raw_custom}."
    )

    result = scan_and_redact(
        sample,
        mode=RedactionMode.PLACEHOLDER,
        custom_patterns=[CustomPatternRule(name="employee_id", pattern=r"EMP-\d{5}")],
    )

    assert result.redaction_applied is True
    assert result.total_entities_detected == 6
    assert result.entity_counts["email"] == 1
    assert result.entity_counts["phone"] == 1
    assert result.entity_counts["gov_id"] == 1
    assert result.entity_counts["financial_card"] == 1
    assert result.entity_counts["api_key_token"] == 1
    assert result.entity_counts["custom:employee_id"] == 1
    assert result.exposure_risk_level == ExposureRiskLevel.CRITICAL
    assert result.payload_sha256 == sha256_digest(sample)

    for secret in (raw_email, raw_phone, raw_ssn, raw_card, raw_key, raw_custom):
        assert secret not in result.redacted_text

    assert "[EMAIL_REDACTED]" in result.redacted_text
    assert "[PHONE_REDACTED]" in result.redacted_text
    assert "[GOV_ID_REDACTED]" in result.redacted_text
    assert "[CARD_REDACTED]" in result.redacted_text
    assert "[API_KEY_REDACTED]" in result.redacted_text
    assert "[EMPLOYEE_ID_REDACTED]" in result.redacted_text


def test_mask_and_hash_token_modes():
    raw_email = "jane.smith@gmail.com"
    text = f"Send report to {raw_email}"

    masked = scan_and_redact(text, mode=RedactionMode.MASK)
    assert masked.redaction_applied is True
    assert raw_email not in masked.redacted_text
    assert "j***@gmail.com" in masked.redacted_text

    hashed = scan_and_redact(text, mode=RedactionMode.HASH_TOKEN)
    assert hashed.redaction_applied is True
    assert raw_email not in hashed.redacted_text
    expected_prefix = sha256_digest(raw_email)[:8]
    assert f"[EMAIL_HASH_{expected_prefix}]" in hashed.redacted_text


def test_clean_text_returns_no_redaction():
    text = "The capital of France is Paris and its population is over two million."
    result = scan_and_redact(text, mode=RedactionMode.PLACEHOLDER)
    assert result.redaction_applied is False
    assert result.total_entities_detected == 0
    assert result.entity_counts == {}
    assert result.exposure_risk_level == ExposureRiskLevel.NONE
    assert result.redacted_text == text


# ---------------------------------------------------------------------------
# Integration tests: Privacy Scan & Safe Audit API Endpoints
# ---------------------------------------------------------------------------

def test_privacy_scan_and_audit_endpoints_never_expose_raw_secrets(client, test_session_factory):
    raw_secret = "ghp_1234567890abcdef1234567890abcdef"
    raw_email = "alice.wonder@corp.io"
    payload_text = f"User {raw_email} leaked token {raw_secret} in prompt."

    scan_resp = client.post(
        "/api/v1/privacy/scan",
        json={"text": payload_text, "mode": "placeholder", "record_audit": True},
    )
    assert scan_resp.status_code == 200
    data = scan_resp.json()
    assert data["redaction_applied"] is True
    assert data["total_entities_detected"] == 2
    assert data["exposure_risk_level"] == "critical"
    assert data["audit_id"].startswith("aud_")
    assert raw_secret not in data["redacted_text"]
    assert raw_email not in data["redacted_text"]
    assert data["scope_notice"]["runs_locally"] is True

    audit_id = data["audit_id"]

    # Check DB directly: zero raw secrets in PrivacyAuditLog
    db = test_session_factory()
    try:
        row = db.query(PrivacyAuditLog).filter(PrivacyAuditLog.audit_id == audit_id).first()
        assert row is not None
        assert raw_secret not in row.entity_counts_json
        assert raw_email not in row.entity_counts_json
        assert raw_secret not in row.summary_status
        assert row.payload_sha256 == sha256_digest(payload_text)
    finally:
        db.close()

    # Check audit list & detail endpoints
    list_resp = client.get("/api/v1/privacy/audits")
    assert list_resp.status_code == 200
    list_json = list_resp.json()
    assert list_json["total"] == 1
    assert raw_secret not in json.dumps(list_json)
    assert raw_email not in json.dumps(list_json)

    detail_resp = client.get(f"/api/v1/privacy/audits/{audit_id}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["audit_id"] == audit_id
    assert raw_secret not in json.dumps(detail_resp.json())

    summary_resp = client.get("/api/v1/privacy/audits/summary")
    assert summary_resp.status_code == 200
    summary = summary_resp.json()
    assert summary["total_audits"] == 1
    assert summary["redacted_audits"] == 1
    assert summary["total_entities_redacted"] == 2


def test_evaluation_submission_with_privacy_guard_redacts_before_storage(client, test_session_factory):
    raw_email = "patient.zero@hospital.org"
    raw_ssn = "987-65-4321"
    resp = client.post(
        "/api/v1/evaluations/",
        json={
            "question": f"Can you summarize the record for {raw_email}?",
            "ai_response": f"The patient SSN is {raw_ssn} and email is {raw_email}.",
            "privacy_guard_enabled": True,
            "redaction_mode": "mask",
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert raw_email not in body["question"]
    assert raw_email not in body["ai_response"]
    assert raw_ssn not in body["ai_response"]
    assert body["privacy_audit"] is not None
    assert body["privacy_audit"]["redaction_applied"] is True
    assert body["privacy_audit"]["submission_id"] == body["id"]

    # Verify DB row itself only holds redacted text
    db = test_session_factory()
    try:
        sub = db.query(EvaluationSubmission).filter(EvaluationSubmission.id == body["id"]).first()
        assert sub is not None
        assert raw_email not in sub.question
        assert raw_email not in sub.ai_response
        assert raw_ssn not in sub.ai_response
    finally:
        db.close()


def test_backward_compatible_evaluation_submission_without_privacy_guard(client):
    resp = client.post(
        "/api/v1/evaluations/",
        json={
            "question": "What is the capital of France and why is it notable?",
            "ai_response": "Paris is the capital of France and a major cultural hub.",
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["privacy_audit"] is None
    assert "Paris" in body["ai_response"]
