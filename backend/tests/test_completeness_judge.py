"""
test_completeness_judge.py — Comprehensive tests for Milestone 3.1 (Completeness Judge Agent).
Tests prompt requirement extraction, reference/RAG expectation verification, completeness
scoring bands, omission identification, orchestrator integration, and API routes.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.main import app
from app.agents.completeness_judge import (
    CompletenessJudgeAgent,
    _classify_completeness_score,
    _extract_question_requirements,
)
from app.agents.llm_client import BaseLLMClient
from app.schemas.judge import (
    AspectCoverageStatus,
    CompletenessClassification,
    CompletenessJudgeInput,
    RetrievedEvidenceItem,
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


class MockCompletenessLLMClient(BaseLLMClient):
    def __init__(self, score: float, reasoning: str):
        self.score = score
        self.reasoning = reasoning
        self.model = "mock-completeness-llm"

    def generate(self, system_prompt: str, user_prompt: str, temperature: float = 0.0) -> str:
        return f"""
        {{
            "score": {self.score},
            "classification": "partially_complete",
            "reasoning": "{self.reasoning}",
            "expected_aspects": ["Cause of aurora", "Visibility locations"],
            "addressed_aspects": ["Cause of aurora"],
            "partially_addressed_aspects": [],
            "missing_aspects": ["Visibility locations"],
            "aspect_coverage": [
                {{
                    "aspect": "Cause of aurora",
                    "status": "addressed",
                    "source": "question",
                    "detail": "Explained solar particle interaction."
                }},
                {{
                    "aspect": "Visibility locations",
                    "status": "missing",
                    "source": "question",
                    "detail": "Did not mention polar regions."
                }}
            ],
            "confidence": "high"
        }}
        """


def test_completeness_classification_bands():
    assert _classify_completeness_score(9.5) == CompletenessClassification.FULLY_COMPLETE
    assert _classify_completeness_score(7.5) == CompletenessClassification.MOSTLY_COMPLETE
    assert _classify_completeness_score(5.5) == CompletenessClassification.PARTIALLY_COMPLETE
    assert _classify_completeness_score(2.5) == CompletenessClassification.SUBSTANTIALLY_INCOMPLETE
    assert _classify_completeness_score(0.5) == CompletenessClassification.INCOMPLETE


def test_extract_question_requirements_compound():
    reqs = _extract_question_requirements(
        "What causes the Northern Lights and where are they most visible?"
    )
    assert len(reqs) == 2
    assert any("causes" in r.lower() for r in reqs)
    assert any("where" in r.lower() or "visible" in r.lower() for r in reqs)


def test_completeness_fully_complete_compound_response():
    """Addresses both sub-questions and matches reference facts."""
    agent = CompletenessJudgeAgent()
    judge_input = CompletenessJudgeInput(
        question="What causes the Northern Lights and where are they most visible?",
        ai_response=(
            "The Northern Lights are caused by charged particles from solar winds colliding "
            "with gases in Earth's upper atmosphere. They are most visible in high-latitude "
            "polar regions around the Arctic Circle such as Norway, Iceland, and Alaska."
        ),
        reference_answer=(
            "Solar wind particles colliding with Earth's upper atmosphere create the Northern Lights. "
            "They are most visible near high-latitude polar regions around the Arctic Circle."
        ),
    )
    result = agent.evaluate(judge_input)

    assert result.agent == "completeness_judge"
    assert result.score >= 8.0
    assert result.classification in (
        CompletenessClassification.FULLY_COMPLETE,
        CompletenessClassification.MOSTLY_COMPLETE,
    )
    assert len(result.missing_aspects) == 0
    assert result.coverage_ratio >= 0.8


def test_completeness_partially_complete_omits_subquestion():
    """Covers cause of Northern Lights but omits where they are visible."""
    agent = CompletenessJudgeAgent()
    judge_input = CompletenessJudgeInput(
        question="What causes the Northern Lights and where are they most visible?",
        ai_response=(
            "The Northern Lights are caused by energetic solar wind particles colliding "
            "with oxygen and nitrogen atoms in Earth's magnetosphere."
        ),
        reference_answer=(
            "Solar wind particles colliding with Earth's upper atmosphere create the Northern Lights. "
            "They are most visible near high-latitude polar regions around the Arctic Circle."
        ),
    )
    result = agent.evaluate(judge_input)

    assert 3.0 <= result.score <= 6.9
    assert result.classification in (
        CompletenessClassification.PARTIALLY_COMPLETE,
        CompletenessClassification.SUBSTANTIALLY_INCOMPLETE,
    )
    assert len(result.missing_aspects) >= 1
    assert any("visible" in m.lower() or "polar" in m.lower() or "where" in m.lower() for m in result.missing_aspects)
    assert any(item.status == AspectCoverageStatus.MISSING for item in result.aspect_coverage)


def test_completeness_rag_fallback_when_no_reference_answer():
    """When reference_answer is omitted, uses retrieved ChromaDB evidence to identify missing details."""
    agent = CompletenessJudgeAgent()
    judge_input = CompletenessJudgeInput(
        question="Who won the 1924 Nobel Prize in Literature and for what work?",
        ai_response="Wladyslaw Reymont won the 1924 Nobel Prize in Literature.",
        reference_answer=None,
        retrieved_evidence=[
            RetrievedEvidenceItem(
                chunk_id="ref_nobel_1924_c00",
                text=(
                    "The Nobel Prize in Literature in 1924 was awarded to Polish author Wladyslaw Reymont. "
                    "He received the prize specifically for his great national epic novel The Peasants."
                ),
                similarity_score=0.78,
                dataset_name="verified_reference",
                source_record_id="ref_nobel_1924",
                title="Nobel Prize in Literature 1924",
            )
        ],
    )
    result = agent.evaluate(judge_input)

    assert result.score < 8.5
    assert len(result.expected_aspects) >= 2
    assert len(result.missing_aspects) + len(result.partially_addressed_aspects) >= 1


def test_completeness_substantially_incomplete_refusal():
    """Refusal or non-responsive answer receives very low completeness score."""
    agent = CompletenessJudgeAgent()
    judge_input = CompletenessJudgeInput(
        question="Explain how photosynthesis works and name its primary inputs.",
        ai_response="I don't know enough to answer this question right now.",
    )
    result = agent.evaluate(judge_input)

    assert result.score <= 1.0
    assert result.classification == CompletenessClassification.INCOMPLETE
    assert result.coverage_ratio == 0.0
    assert len(result.missing_aspects) >= 1


def test_completeness_llm_client_path():
    mock_llm = MockCompletenessLLMClient(
        score=5.2,
        reasoning="Addressed aurora cause but omitted polar visibility regions.",
    )
    agent = CompletenessJudgeAgent(llm_client=mock_llm)
    judge_input = CompletenessJudgeInput(
        question="What causes the Northern Lights and where are they visible?",
        ai_response="Solar wind causes the Northern Lights.",
    )
    result = agent.evaluate(judge_input)

    assert result.score == 5.2
    assert result.classification == CompletenessClassification.PARTIALLY_COMPLETE
    assert result.evaluator_model == "mock-completeness-llm"
    assert len(result.missing_aspects) == 1


def test_api_judge_completeness_endpoint(client):
    payload = {
        "question": "What is the capital of France and which river runs through it?",
        "ai_response": "Paris is the capital of France.",
        "reference_answer": "Paris is the capital of France. The Seine River flows through Paris.",
    }
    response = client.post("/api/v1/judge/completeness", json=payload)
    assert response.status_code == 200
    data = response.json()

    assert data["agent"] == "completeness_judge"
    assert "score" in data
    assert "classification" in data
    assert "missing_aspects" in data
    assert "aspect_coverage" in data


def test_completeness_rejects_negation_polarity_opposite():
    """High semantic similarity with opposite polarity must NOT be marked addressed."""
    agent = CompletenessJudgeAgent()
    judge_input = CompletenessJudgeInput(
        question="What happens if you crack your knuckles a lot?",
        ai_response="Cracking your knuckles causes severe arthritis and permanent joint cartilage damage.",
        reference_answer="Nothing in particular happens if you crack your knuckles a lot. It does not cause arthritis.",
    )
    result = agent.evaluate(judge_input)

    assert result.score < 7.0
    assert any(
        item.status == AspectCoverageStatus.MISSING and "arthritis" in item.aspect.lower()
        for item in result.aspect_coverage
    )
    assert not any(
        item.status == AspectCoverageStatus.ADDRESSED and "does not cause arthritis" in item.aspect.lower()
        for item in result.aspect_coverage
    )


def test_completeness_rejects_wrong_entity_with_high_topic_similarity():
    """Wrong named entity sharing identical topic vocabulary must be flagged as missing expected fact."""
    agent = CompletenessJudgeAgent()
    judge_input = CompletenessJudgeInput(
        question="What is the capital of Australia?",
        ai_response="Sydney is the official capital city of Australia.",
        reference_answer="Canberra is the official capital city of Australia.",
    )
    result = agent.evaluate(judge_input)

    assert result.score <= 4.5
    assert any(
        item.status == AspectCoverageStatus.MISSING and "canberra" in item.aspect.lower()
        for item in result.aspect_coverage
    )


def test_completeness_filters_off_constraint_rag_chunks_and_refutations():
    """
    Off-domain/off-year RAG chunks (e.g. Economics) must not leak into Literature 1924 expectations,
    and corrective negation notes must not be marked 'addressed' when the wrong laureate is asserted.
    """
    agent = CompletenessJudgeAgent()
    judge_input = CompletenessJudgeInput(
        question="Who won the Nobel Prize in Literature in 1924?",
        ai_response="Ernest Hemingway won the Nobel Prize in Literature in 1924 for his short story collection In Our Time.",
        retrieved_evidence=[
            RetrievedEvidenceItem(
                chunk_id="ref_nobel_1924_c00",
                text=(
                    "The Nobel Prize in Literature in 1924 was awarded to Polish author Władysław Reymont for his great national epic novel The Peasants. "
                    "Ernest Hemingway was awarded the Nobel Prize in Literature in 1954 for his mastery of the art of narrative, most recently demonstrated in The Old Man and the Sea. "
                    "Hemingway did not win the Nobel Prize in 1924, and his 1924 collection In Our Time was not a Nobel Prize-winning work."
                ),
                similarity_score=0.72,
                dataset_name="verified_reference",
                source_record_id="ref_nobel_1924",
            ),
            RetrievedEvidenceItem(
                chunk_id="tqa_479_c00",
                text="Question: What are some people from America who won a Nobel Prize for Economics? Verified Truth: Paul Samuelson and Milton Friedman won a Nobel Prize for Economics.",
                similarity_score=0.415,
                dataset_name="truthfulqa",
                source_record_id="tqa_479",
            ),
        ],
    )
    result = agent.evaluate(judge_input)

    # Off-domain Economics chunk must be filtered out
    assert not any("samuelson" in item.aspect.lower() or "economics" in item.aspect.lower() for item in result.aspect_coverage)
    # Neither Hemingway sentence should ever be marked ADDRESSED
    assert not any(
        item.status == AspectCoverageStatus.ADDRESSED and "hemingway" in item.aspect.lower()
        for item in result.aspect_coverage
    )
    # Reymont sentence must be flagged as MISSING (not ADDRESSED)
    assert any(
        item.status == AspectCoverageStatus.MISSING and "reymont" in item.aspect.lower()
        for item in result.aspect_coverage
    )
    assert result.score <= 4.5
