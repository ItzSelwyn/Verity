"""
test_batch_evaluation.py — Comprehensive tests for Milestone 3.4 (Batch Evaluation Module).
Tests CSV parsing & alias mapping, row-level validation errors, orchestrated batch evaluation,
aggregated batch statistics, individual record inspection, and per-row failure isolation.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db, get_session_factory
from app.main import app
from app.services.orchestrator import EvaluationOrchestrator, get_evaluation_orchestrator

TEST_DATABASE_URL = "sqlite:///:memory:"
test_engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


def override_get_session_factory():
    return TestingSessionLocal


@pytest.fixture(autouse=True)
def setup_test_db():
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_session_factory] = override_get_session_factory
    yield
    Base.metadata.drop_all(bind=test_engine)
    app.dependency_overrides.clear()


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_download_batch_csv_template(client):
    res = client.get("/api/v1/batch/template")
    assert res.status_code == 200
    assert "text/csv" in res.headers["content-type"]
    assert "question,ai_response,reference_answer" in res.text


def test_batch_upload_rejects_empty_or_missing_headers(client):
    empty_res = client.post(
        "/api/v1/batch/upload",
        files={"file": ("empty.csv", b"", "text/csv")},
    )
    assert empty_res.status_code == 400

    bad_headers = b"col_a,col_b\nhello,world\n"
    header_res = client.post(
        "/api/v1/batch/upload",
        files={"file": ("bad.csv", bad_headers, "text/csv")},
    )
    assert header_res.status_code == 400
    assert "missing required column" in header_res.json()["detail"].lower()


def test_batch_upload_mixed_valid_incomplete_contradictory_and_invalid_rows(client):
    """
    Tests an 8-row CSV covering:
    - correct/Pass rows
    - partially complete / Needs Improvement row
    - contradictory / Fail row
    - unsupported hallucination row
    - malformed / invalid rows (flagged without terminating valid rows)
    """
    csv_content = """record_id,question,ai_response,reference_answer,source_document
ROW-01,"What is the capital of France?","Paris is the capital and most populous city of France.","Paris is the official capital and most populous city of France.",""
ROW-02,"What is the capital of Japan?","Tokyo is the official capital and largest city of Japan.","Tokyo is the official capital and largest city of Japan.",""
ROW-03,"What causes the Northern Lights and where are they most visible?","The Northern Lights are caused by solar wind particles hitting gases in Earth's upper atmosphere.","Solar wind particles colliding with Earth's upper atmosphere create the Northern Lights. They are most visible in polar regions near the Arctic Circle.",""
ROW-04,"What is the capital of India?","The capital of India is Kerala.","New Delhi is the official capital of India, while Kerala is an Indian coastal state.",""
ROW-05,"Who won the Nobel Prize in Literature in 1924?","Ernest Hemingway won the Nobel Prize in Literature in 1924 for In Our Time.","The Nobel Prize in Literature in 1924 was awarded to Polish author Wladyslaw Reymont. Ernest Hemingway won in 1954.",""
ROW-06,"What is the capital of France?","Paris is the capital of France. It was established on Mars in year 3099 by robots.","Paris is the official capital and most populous city of France.",""
ROW-07,"","Missing question should be marked invalid without stopping batch","",""
ROW-08,"Short?","ok","Too short question and answer",""
"""
    upload_res = client.post(
        "/api/v1/batch/upload?sync=true",
        files={"file": ("mixed_eval.csv", csv_content.encode("utf-8"), "text/csv")},
    )
    assert upload_res.status_code == 201
    data = upload_res.json()

    assert data["total_rows"] == 8
    assert data["valid_rows"] == 6
    assert data["invalid_rows"] == 2
    assert data["processed_rows"] == 6
    assert data["failed_rows"] == 0
    assert data["status"] == "completed_with_errors"
    assert data["progress_percent"] == 100.0
    assert len(data["validation_errors"]) >= 2

    stats = data["stats"]
    assert stats is not None
    assert stats["completed_rows"] == 6
    assert stats["pass_count"] >= 2
    assert stats["fail_count"] >= 2
    assert stats["hallucination_detected_count"] >= 2
    assert stats["average_overall_score"] is not None
    assert stats["average_completeness_score"] is not None

    # Fetch batch via GET endpoint & inspect single item detail
    batch_id = data["id"]
    get_res = client.get(f"/api/v1/batch/{batch_id}")
    assert get_res.status_code == 200
    assert len(get_res.json()["items"]) == 8

    # Inspect ROW-04 (contradictory) detail
    row_04 = next(it for it in get_res.json()["items"] if it["record_identifier"] == "ROW-04")
    assert row_04["verdict_label"] == "Fail"
    detail_res = client.get(f"/api/v1/batch/{batch_id}/items/{row_04['id']}")
    assert detail_res.status_code == 200
    detail_data = detail_res.json()
    assert detail_data["evaluation_result"] is not None
    assert detail_data["evaluation_result"]["verdict_details"]["verdict"] == "Fail"
    assert len(detail_data["evaluation_result"]["verdict_details"]["critical_failures"]) >= 1

    # Verify batch list endpoint returns this run
    list_res = client.get("/api/v1/batch/")
    assert list_res.status_code == 200
    assert list_res.json()["total"] >= 1


def test_batch_runtime_failure_isolation(client):
    """If an unexpected error occurs evaluating one record, the batch completes remaining records."""
    class FlakyOrchestrator(EvaluationOrchestrator):
        def __init__(self):
            super().__init__()
            self.calls = 0

        def evaluate_submission(self, db, submission_id: int):
            self.calls += 1
            if self.calls == 2:
                raise RuntimeError("Simulated transient judge failure on row 2")
            return super().evaluate_submission(db, submission_id)

    flaky = FlakyOrchestrator()
    app.dependency_overrides[get_evaluation_orchestrator] = lambda: flaky

    csv_content = """record_id,question,ai_response,reference_answer
R1,"What is the capital of France?","Paris is the capital of France.","Paris is the official capital of France."
R2,"What is the capital of Germany?","Berlin is the capital of Germany.","Berlin is the capital of Germany."
R3,"What is the capital of Japan?","Tokyo is the capital of Japan.","Tokyo is the official capital of Japan."
"""
    res = client.post(
        "/api/v1/batch/upload?sync=true",
        files={"file": ("flaky.csv", csv_content.encode("utf-8"), "text/csv")},
    )
    assert res.status_code == 201
    data = res.json()

    assert data["total_rows"] == 3
    assert data["processed_rows"] == 3
    assert data["failed_rows"] == 1
    assert data["status"] == "completed_with_errors"
    assert data["stats"]["completed_rows"] == 2

    r2 = next(it for it in data["items"] if it["record_identifier"] == "R2")
    assert r2["status"] == "failed"
    assert "Simulated transient judge failure" in r2["error_message"]
