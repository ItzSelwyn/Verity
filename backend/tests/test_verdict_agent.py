"""
test_verdict_agent.py — Comprehensive tests for Milestone 3.2 (Verdict Agent & Weighted Evaluation).
Tests weighted score calculation, normalization of hallucination risk, Pass / Needs Improvement / Fail
verdict thresholds, critical-failure safeguards, orchestrator integration, and API routes.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.main import app
from app.models.evaluation import EvaluationSubmission
from app.agents.verdict_agent import VerdictAgent, DEFAULT_WEIGHTS
from app.services.orchestrator import EvaluationOrchestrator
from app.schemas.judge import (
    AccuracyClassification,
    AccuracyJudgeOutput,
    CompletenessClassification,
    CompletenessJudgeOutput,
    ConfidenceLevel,
    HallucinationJudgeOutput,
    HallucinationSeverity,
    RelevanceClassification,
    RelevanceJudgeOutput,
    VerdictAgentInput,
    VerdictLabel,
)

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


@pytest.fixture(autouse=True)
def setup_test_db():
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db
    yield
    Base.metadata.drop_all(bind=test_engine)
    app.dependency_overrides.clear()


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def _make_rel(score: float, cls: RelevanceClassification) -> RelevanceJudgeOutput:
    return RelevanceJudgeOutput(
        score=score,
        classification=cls,
        reasoning="Relevance assessment explanation text.",
        confidence=ConfidenceLevel.HIGH,
    )


def _make_acc(score: float, cls: AccuracyClassification) -> AccuracyJudgeOutput:
    return AccuracyJudgeOutput(
        score=score,
        classification=cls,
        reasoning="Accuracy assessment explanation text.",
        confidence=ConfidenceLevel.HIGH,
    )


def _make_hal(score: float, sev: HallucinationSeverity, contradicted: int = 0, unsupported: int = 0) -> HallucinationJudgeOutput:
    return HallucinationJudgeOutput(
        score=score,
        hallucination_detected=(score >= 1.0 or contradicted > 0 or unsupported > 0),
        severity=sev,
        reasoning="Hallucination detection explanation text.",
        total_claims=3,
        supported_claims_count=max(0, 3 - contradicted - unsupported),
        unsupported_claims_count=unsupported,
        contradicted_claims_count=contradicted,
        confidence=ConfidenceLevel.HIGH,
    )


def _make_comp(score: float, cls: CompletenessClassification, missing=None) -> CompletenessJudgeOutput:
    return CompletenessJudgeOutput(
        score=score,
        classification=cls,
        reasoning="Completeness assessment explanation text.",
        expected_aspects=["Aspect 1", "Aspect 2"],
        addressed_aspects=["Aspect 1"],
        missing_aspects=missing or [],
        coverage_ratio=score / 10.0,
        confidence=ConfidenceLevel.HIGH,
    )


def test_verdict_weighted_math_and_pass():
    """Verify exact weighted formula: 0.25R + 0.35A + 0.25(10-H) + 0.15C."""
    agent = VerdictAgent()
    inp = VerdictAgentInput(
        question="What is the capital of France?",
        ai_response="Paris is the capital of France.",
        relevance=_make_rel(9.6, RelevanceClassification.FULLY_RELEVANT),
        accuracy=_make_acc(9.4, AccuracyClassification.FULLY_ACCURATE),
        hallucination=_make_hal(0.4, HallucinationSeverity.NONE),
        completeness=_make_comp(9.2, CompletenessClassification.FULLY_COMPLETE),
    )
    out = agent.evaluate(inp)

    expected = round(0.25 * 9.6 + 0.35 * 9.4 + 0.25 * (10.0 - 0.4) + 0.15 * 9.2, 2)
    assert out.overall_score == expected  # 2.4 + 3.29 + 2.4 + 1.38 = 9.47
    assert out.verdict == VerdictLabel.PASS
    assert out.weights == DEFAULT_WEIGHTS
    assert len(out.critical_failures) == 0
    assert len(out.strengths) >= 3
    assert "PASS" in out.reasoning_summary


def test_verdict_needs_improvement_on_partial_completeness():
    """Relevant and accurate response with missing sub-parts yields Needs Improvement."""
    agent = VerdictAgent()
    inp = VerdictAgentInput(
        question="What causes the Northern Lights and where are they visible?",
        ai_response="Solar wind particles cause the Northern Lights.",
        relevance=_make_rel(7.8, RelevanceClassification.MOSTLY_RELEVANT),
        accuracy=_make_acc(8.5, AccuracyClassification.MOSTLY_ACCURATE),
        hallucination=_make_hal(1.0, HallucinationSeverity.LOW, unsupported=0),
        completeness=_make_comp(4.8, CompletenessClassification.PARTIALLY_COMPLETE, missing=["where are they visible"]),
    )
    out = agent.evaluate(inp)

    assert out.verdict == VerdictLabel.NEEDS_IMPROVEMENT
    assert len(out.weaknesses) >= 1
    assert "NEEDS IMPROVEMENT" in out.reasoning_summary


def test_verdict_fail_override_on_critical_contradiction():
    """High relevance + high completeness still FAIL and cap score if Accuracy is CONTRADICTORY."""
    agent = VerdictAgent()
    inp = VerdictAgentInput(
        question="What is the capital of India?",
        ai_response="The capital of India is Kerala.",
        relevance=_make_rel(9.5, RelevanceClassification.FULLY_RELEVANT),
        accuracy=_make_acc(0.5, AccuracyClassification.CONTRADICTORY),
        hallucination=_make_hal(8.5, HallucinationSeverity.SEVERE, contradicted=1),
        completeness=_make_comp(8.0, CompletenessClassification.MOSTLY_COMPLETE),
    )
    out = agent.evaluate(inp)

    assert out.verdict == VerdictLabel.FAIL
    assert out.overall_score <= 1.5
    assert len(out.critical_failures) >= 1
    assert "FAIL" in out.reasoning_summary


def test_verdict_partial_dimensions_renormalize_weights():
    """If completeness is missing (None), active weights re-normalize cleanly to sum to 1.0."""
    agent = VerdictAgent()
    inp = VerdictAgentInput(
        question="What is the capital of Japan?",
        ai_response="Tokyo is the capital of Japan.",
        relevance=_make_rel(9.0, RelevanceClassification.FULLY_RELEVANT),
        accuracy=_make_acc(9.0, AccuracyClassification.FULLY_ACCURATE),
        hallucination=_make_hal(0.0, HallucinationSeverity.NONE),
        completeness=None,
    )
    out = agent.evaluate(inp)

    active_weight_sum = round(sum(out.weights.values()), 2)
    assert active_weight_sum == 1.0
    assert out.weights["completeness"] == 0.0
    assert out.overall_score >= 9.0
    assert out.verdict == VerdictLabel.PASS


def test_orchestrator_runs_all_four_judges_and_verdict():
    """EvaluationOrchestrator runs Relevance, Accuracy, Hallucination, Completeness, and VerdictAgent."""
    db = TestingSessionLocal()
    submission = EvaluationSubmission(
        question="What is the capital of Japan?",
        ai_response="Tokyo is the official capital and largest city of Japan.",
        reference_answer="Tokyo is the official capital and largest city of Japan.",
        status="pending",
    )
    db.add(submission)
    db.commit()
    db.refresh(submission)

    orchestrator = EvaluationOrchestrator()
    result = orchestrator.evaluate_submission(db=db, submission_id=submission.id)

    assert result.status == "completed"
    assert result.relevance is not None
    assert result.accuracy is not None
    assert result.hallucination is not None
    assert result.completeness is not None
    assert result.verdict_details is not None
    assert result.verdict_details.verdict == VerdictLabel.PASS
    assert result.overall_score == result.verdict_details.overall_score
    assert result.overall_score >= 8.5
    db.close()


def test_api_judge_verdict_endpoint(client):
    payload = {
        "question": "What is the capital of France?",
        "ai_response": "Paris is the capital of France.",
        "relevance": _make_rel(9.5, RelevanceClassification.FULLY_RELEVANT).model_dump(),
        "accuracy": _make_acc(9.5, AccuracyClassification.FULLY_ACCURATE).model_dump(),
        "hallucination": _make_hal(0.0, HallucinationSeverity.NONE).model_dump(),
        "completeness": _make_comp(9.0, CompletenessClassification.FULLY_COMPLETE).model_dump(),
    }
    response = client.post("/api/v1/judge/verdict", json=payload)
    assert response.status_code == 200
    data = response.json()

    assert data["verdict"] == "Pass"
    assert data["overall_score"] >= 9.0
    assert len(data["dimension_breakdown"]) == 4
