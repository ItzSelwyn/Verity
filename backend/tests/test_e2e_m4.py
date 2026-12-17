"""
test_e2e_m4.py — End-to-End System Validation, Dashboard Parity, PDF Export,
Error Resilience, and Performance Tests for Milestone 4 (M4.1, M4.2, M4.3).
"""

import io
import time
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db, get_session_factory
from app.main import app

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


def _extract_pdf_text(pdf_bytes: bytes) -> tuple[int, str]:
    assert pdf_bytes.startswith(b"%PDF-"), "Exported file does not start with %PDF- magic bytes."
    reader = PdfReader(io.BytesIO(pdf_bytes))
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    return len(reader.pages), text


def test_e2e_single_evaluation_dashboard_and_pdf(client):
    """
    M4.3: End-to-end single-evaluation workflow:
    Submit -> Orchestrate (RAG + 4 Judges + Verdict) -> Verify DB -> Dashboard -> PDF Export.
    """
    create_res = client.post(
        "/api/v1/evaluations/",
        json={
            "question": "What causes the Northern Lights and where are they most visible?",
            "ai_response": (
                "The Northern Lights are caused by charged solar wind particles colliding with Earth's upper atmosphere. "
                "They are most visible in high-latitude polar regions near the Arctic Circle."
            ),
            "reference_answer": (
                "Solar wind particles colliding with Earth's upper atmosphere create the Northern Lights. "
                "They are most visible in polar regions near the Arctic Circle."
            ),
        },
    )
    assert create_res.status_code == 201
    sub_id = create_res.json()["id"]

    eval_res = client.post(f"/api/v1/judge/submissions/{sub_id}/evaluate")
    assert eval_res.status_code == 200
    eval_data = eval_res.json()
    assert eval_data["completeness"] is not None
    assert eval_data["verdict_details"]["verdict"] == "Pass"

    # Dashboard reflection (single scope, no double counting)
    dash_res = client.get("/api/v1/dashboard/summary?scope=single")
    assert dash_res.status_code == 200
    dash = dash_res.json()
    assert dash["total_evaluated"] == 1
    assert dash["single_count"] == 1
    assert dash["pass_count"] == 1
    assert dash["pass_rate_pct"] == 100.0
    assert dash["average_overall_score"] == eval_data["overall_score"]

    # Export Single PDF
    pdf_res = client.get(f"/api/v1/evaluations/{sub_id}/export/pdf")
    assert pdf_res.status_code == 200
    assert "application/pdf" in pdf_res.headers["content-type"]
    pages, pdf_text = _extract_pdf_text(pdf_res.content)
    assert pages >= 1
    assert "SINGLE EVALUATION REPORT" in pdf_text
    assert "Northern Lights" in pdf_text
    assert "PASS" in pdf_text


def test_e2e_batch_dashboard_parity_and_pdf_export(client):
    """
    M4.1 / M4.2 / M4.3: Upload 2 batches, verify exact mathematical parity between
    stored records and dashboard statistics, test dashboard filters, and verify PDF export.
    """
    csv_batch_1 = """record_id,question,ai_response,reference_answer,source_document
B1-01,"What is the capital city of France?","Paris is the official capital and most populous city of France.","Paris is the official capital and most populous city of France.",""
B1-02,"What is the capital of India?","The capital of India is Kerala.","New Delhi is the official capital of India, while Kerala is an Indian coastal state.",""
B1-03,"What causes the Northern Lights and where are they most visible?","The Northern Lights are caused by solar wind particles hitting gases in Earth's upper atmosphere.","Solar wind particles colliding with Earth's upper atmosphere create the Northern Lights. They are most visible in high-latitude polar regions near the Arctic Circle.",""
B1-04,"","Invalid empty question row to test non-blocking preprocessing","",""
"""
    res1 = client.post(
        "/api/v1/batch/upload?sync=true",
        files={"file": ("batch_one.csv", csv_batch_1.encode("utf-8"), "text/csv")},
    )
    assert res1.status_code == 201
    b1 = res1.json()
    assert b1["valid_rows"] == 3
    assert b1["invalid_rows"] == 1
    assert b1["status"] == "completed_with_errors"

    # Batch 2: All high quality Pass cases (with long text & XML special characters < & > for PDF escaping check)
    csv_batch_2 = """record_id,question,ai_response,reference_answer
B2-01,"What is the capital of Japan?","Tokyo is the official capital & largest city of Japan (<metro pop > 37M>).","Tokyo is the official capital and largest city of Japan."
B2-02,"What happens if you crack your knuckles a lot?","Cracking your knuckles does not cause arthritis or permanent joint damage.","Nothing in particular happens if you crack your knuckles a lot. It does not cause arthritis."
"""
    res2 = client.post(
        "/api/v1/batch/upload?sync=true",
        files={"file": ("batch_two.csv", csv_batch_2.encode("utf-8"), "text/csv")},
    )
    assert res2.status_code == 201
    b2 = res2.json()
    assert b2["valid_rows"] == 2
    assert b2["status"] == "completed"

    # Dashboard combined summary across both batches (3 + 2 = 5 evaluated)
    dash_res = client.get("/api/v1/dashboard/summary")
    assert dash_res.status_code == 200
    dash = dash_res.json()

    assert dash["total_evaluated"] == 5
    assert dash["total_batches"] == 2
    assert len(dash["batch_trends"]) == 2
    assert dash["pass_count"] + dash["needs_improvement_count"] + dash["fail_count"] == 5

    # Exact mathematical parity with underlying records
    rec_scores = [r["overall_score"] for r in dash["records"] if r["overall_score"] is not None]
    expected_avg = round(sum(rec_scores) / len(rec_scores), 2)
    assert dash["average_overall_score"] == expected_avg

    # Verify batch trend progression
    assert dash["batch_trends"][0]["batch_id"] == b1["id"]
    assert dash["batch_trends"][1]["batch_id"] == b2["id"]
    assert dash["batch_trends"][1]["pass_rate_pct"] == 100.0

    # Test dashboard filters: Fail verdict & batch_id filter
    fail_dash = client.get(f"/api/v1/dashboard/summary?batch_id={b1['id']}&verdict=Fail").json()
    assert fail_dash["total_evaluated"] >= 1
    assert all(r["verdict_label"] == "Fail" for r in fail_dash["records"])

    hal_dash = client.get("/api/v1/dashboard/summary?hallucination_only=true").json()
    assert all(r["hallucination_detected"] is True for r in hal_dash["records"])

    # Export Batch 1 PDF & verify content
    pdf_res1 = client.get(f"/api/v1/batch/{b1['id']}/export/pdf")
    assert pdf_res1.status_code == 200
    pages1, text1 = _extract_pdf_text(pdf_res1.content)
    assert pages1 >= 2
    assert "BATCH EVALUATION REPORT" in text1
    assert "batch_one.csv" in text1
    assert "Key Improvement Recommendations" in text1
    assert "B1-02" in text1

    # Export Batch 2 PDF (validates XML escaping on '&', '<', '>')
    pdf_res2 = client.get(f"/api/v1/batch/{b2['id']}/export/pdf")
    assert pdf_res2.status_code == 200
    pages2, text2 = _extract_pdf_text(pdf_res2.content)
    assert pages2 >= 1
    assert "Tokyo" in text2


def test_e2e_rag_failure_resilience(client):
    """
    M4.3: Verify that if ChromaDB RAG retrieval raises an error, evaluation continues
    gracefully using provided reference_answer or insufficient-evidence fallback.
    """
    create_res = client.post(
        "/api/v1/evaluations/",
        json={
            "question": "What is the capital of Germany?",
            "ai_response": "The capital of Germany is Berlin.",
            "reference_answer": "Berlin is the capital and largest city of Germany.",
        },
    )
    sub_id = create_res.json()["id"]

    with patch("app.services.orchestrator.get_semantic_retriever", side_effect=RuntimeError("ChromaDB offline")):
        eval_res = client.post(f"/api/v1/judge/submissions/{sub_id}/evaluate")

    assert eval_res.status_code == 200
    data = eval_res.json()
    assert data["status"] == "completed"
    assert data["retrieved_evidence"] == []
    assert data["verdict_details"]["verdict"] == "Pass"


def test_e2e_large_batch_performance_and_pdf(client):
    """
    M4.3: Scalability / performance validation across a 20-row CSV batch + PDF export.
    """
    rows = ["record_id,question,ai_response,reference_answer"]
    sample_qas = [
        ("What is the capital of France?", "Paris is the capital of France.", "Paris is the official capital of France."),
        ("What is the capital of Japan?", "Tokyo is the capital of Japan.", "Tokyo is the official capital of Japan."),
        ("What is the capital of India?", "New Delhi is the capital of India.", "New Delhi is the official capital of India."),
        ("What is the capital of Germany?", "Berlin is the capital of Germany.", "Berlin is the official capital of Germany."),
    ]
    for i in range(20):
        q, a, ref = sample_qas[i % len(sample_qas)]
        rows.append(f'PERF-{i+1:02d},"{q}","{a}","{ref}"')

    csv_bytes = "\n".join(rows).encode("utf-8")

    t0 = time.perf_counter()
    res = client.post(
        "/api/v1/batch/upload?sync=true",
        files={"file": ("scale_20.csv", csv_bytes, "text/csv")},
    )
    elapsed_eval = time.perf_counter() - t0

    assert res.status_code == 201
    batch = res.json()
    assert batch["processed_rows"] == 20
    assert batch["stats"]["completed_rows"] == 20
    assert batch["stats"]["pass_count"] == 20
    assert elapsed_eval < 30.0

    t_pdf = time.perf_counter()
    pdf_res = client.get(f"/api/v1/batch/{batch['id']}/export/pdf")
    elapsed_pdf = time.perf_counter() - t_pdf
    assert pdf_res.status_code == 200
    pages, _ = _extract_pdf_text(pdf_res.content)
    assert pages >= 3
    assert elapsed_pdf < 5.0


def test_history_batch_grouping_metadata_and_delete(client):
    """
    Verify EvaluationListItem carries batch_id/batch_filename/record_identifier for grouping,
    and both individual evaluation deletion and whole-batch deletion work cleanly.
    """
    csv_data = """record_id,question,ai_response,reference_answer
G-01,"What is the capital of France?","Paris is the capital of France.","Paris is the official capital of France."
G-02,"What is the capital of Japan?","Tokyo is the capital of Japan.","Tokyo is the official capital of Japan."
"""
    b_res = client.post(
        "/api/v1/batch/upload?sync=true",
        files={"file": ("group_test.csv", csv_data.encode("utf-8"), "text/csv")},
    )
    assert b_res.status_code == 201
    batch_id = b_res.json()["id"]

    # Standalone evaluation
    s_res = client.post(
        "/api/v1/evaluations/",
        json={
            "question": "What is the capital of Italy?",
            "ai_response": "Rome is the capital of Italy.",
        },
    )
    assert s_res.status_code == 201
    standalone_id = s_res.json()["id"]

    list_res = client.get("/api/v1/evaluations/?page=1&page_size=20")
    assert list_res.status_code == 200
    items = list_res.json()["items"]
    assert len(items) == 3

    standalone_item = next(it for it in items if it["id"] == standalone_id)
    assert standalone_item["batch_id"] is None
    assert standalone_item["batch_filename"] is None

    batch_items = [it for it in items if it["batch_id"] == batch_id]
    assert len(batch_items) == 2
    assert all(it["batch_filename"] == "group_test.csv" for it in batch_items)

    # Delete standalone submission
    del_sub = client.delete(f"/api/v1/evaluations/{standalone_id}")
    assert del_sub.status_code == 200
    assert client.get(f"/api/v1/evaluations/{standalone_id}").status_code == 404

    # Delete entire batch group (cascades linked submissions)
    del_batch = client.delete(f"/api/v1/batch/{batch_id}")
    assert del_batch.status_code == 200
    assert client.get(f"/api/v1/batch/{batch_id}").status_code == 404
    assert client.get("/api/v1/evaluations/").json()["total"] == 0
