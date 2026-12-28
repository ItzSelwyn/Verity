"""
test_dynamic_evidence.py — Tests for Verity's Dynamic Evidence & Freshness Engine:
  1. Temporal Knowledge Decay (time-sensitive vs timeless intent, decay & staleness warnings)
  2. Live Wikipedia / DuckDuckGo Web Fallback (semantic re-scoring, provenance, offline resilience)
  3. Adversarial Counter-Evidence Engine ("Devil's Advocate" query decoupling & conflict detection)
  4. Unified DynamicEvidenceEngine, Orchestrator integration, and /api/v1/retrieval/dynamic endpoint
"""

from datetime import date
from unittest.mock import MagicMock

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.rag.adversarial import (
    AdversarialCounterChecker,
    build_counter_queries,
    detect_conflict_signal,
)
from app.rag.dynamic_retrieval import DynamicEvidenceEngine
from app.rag.freshness import assess_evidence_freshness, classify_temporal_intent
from app.rag.retriever import RetrievalPackage, RetrievedEvidence
from app.rag.web_retriever import LiveWebRetriever, build_search_query


# ---------------------------------------------------------------------------
# 1. Temporal Knowledge Decay Tests
# ---------------------------------------------------------------------------

def test_temporal_intent_classification():
    ref_today = date(2026, 12, 28)

    t1 = classify_temporal_intent("Who is the current Prime Minister of India?", reference_date=ref_today)
    assert t1.is_time_sensitive is True
    assert t1.label == "time_sensitive"

    t2 = classify_temporal_intent("Who won the Nobel Prize in Literature in 2025?", reference_date=ref_today)
    assert t2.is_time_sensitive is True

    h1 = classify_temporal_intent("Who won the Nobel Prize in Literature in 1924?", reference_date=ref_today)
    assert h1.is_time_sensitive is False
    assert h1.label == "timeless"

    h2 = classify_temporal_intent("What is the capital city of France?", reference_date=ref_today)
    assert h2.is_time_sensitive is False
    assert h2.label == "timeless"


def test_evidence_freshness_decay_flags_stale_benchmark_only_for_time_sensitive():
    ref_today = date(2026, 12, 28)

    # Historical prompt against 2016 SQuAD remains timeless (no stale penalty)
    hist_assess = assess_evidence_freshness(
        question="What is the capital city of France?",
        dataset_name="squad",
        reference_date=ref_today,
    )
    assert hist_assess.freshness_status == "timeless"
    assert hist_assess.decay_factor == 1.0
    assert hist_assess.warning is None

    # Current-affairs prompt against 2016 SQuAD flags stale + temporal decay
    live_assess = assess_evidence_freshness(
        question="Who is the current CEO of Microsoft?",
        dataset_name="squad",
        reference_date=ref_today,
    )
    assert live_assess.freshness_status == "stale"
    assert live_assess.decay_factor < 1.0
    assert live_assess.warning is not None
    assert "stale" in live_assess.warning.lower()

    # Live Wikipedia is always fresh
    wiki_assess = assess_evidence_freshness(
        question="Who is the current CEO of Microsoft?",
        dataset_name="live_wikipedia",
        reference_date=ref_today,
    )
    assert wiki_assess.freshness_status == "fresh"
    assert wiki_assess.decay_factor == 1.0


# ---------------------------------------------------------------------------
# 2. Live Wikipedia & DuckDuckGo Fallback Tests
# ---------------------------------------------------------------------------

def test_build_search_query_strips_interrogatives():
    assert "Prime Minister of India" in build_search_query("Who is the Prime Minister of India?")
    assert "FastAPI" in build_search_query("Explain what is FastAPI")


def test_live_wikipedia_retriever_parses_and_rescores_passages():
    def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        if params.get("list") == "search":
            return httpx.Response(
                200,
                json={
                    "query": {
                        "search": [
                            {"pageid": 12345, "title": "FastAPI", "snippet": "FastAPI web framework"}
                        ]
                    }
                },
            )
        if "extracts" in (params.get("prop") or ""):
            return httpx.Response(
                200,
                json={
                    "query": {
                        "pages": {
                            "12345": {
                                "pageid": 12345,
                                "title": "FastAPI",
                                "fullurl": "https://en.wikipedia.org/wiki/FastAPI",
                                "extract": "FastAPI is a modern, fast web framework for building APIs with Python based on standard type hints.",
                            }
                        }
                    }
                },
            )
        return httpx.Response(404)

    mock_client = httpx.Client(transport=httpx.MockTransport(handler))
    web_retriever = LiveWebRetriever(http_client=mock_client, similarity_threshold=0.20)
    results = web_retriever.retrieve("What is FastAPI in Python?", top_k=2)

    assert len(results) == 1
    item = results[0]
    assert item.dataset_name == "live_wikipedia"
    assert item.freshness_status == "fresh"
    assert item.evidence_role == "live_fallback"
    assert item.source_url == "https://en.wikipedia.org/wiki/FastAPI"
    assert item.similarity_score >= 0.40


def test_live_web_retriever_handles_network_failures_gracefully():
    def failing_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("No internet in sandbox", request=request)

    mock_client = httpx.Client(transport=httpx.MockTransport(failing_handler))
    web_retriever = LiveWebRetriever(http_client=mock_client)
    results = web_retriever.retrieve("Who is the current Prime Minister of India?")
    assert results == []


# ---------------------------------------------------------------------------
# 3. Adversarial Counter-Evidence ("Devil's Advocate") Tests
# ---------------------------------------------------------------------------

def test_adversarial_counter_queries_and_conflict_detection():
    queries = build_counter_queries(
        question="Who won the Nobel Prize in Literature in 1924?",
        ai_response="Ernest Hemingway won the Nobel Prize in Literature in 1924.",
    )
    assert len(queries) >= 2
    # First slot query should decouple the AI's entity ("hemingway") from the question slot ("nobel", "literature", "1924")
    assert "hemingway" not in queries[0].lower()
    assert "1924" in queries[0]

    # Polarity conflict detection
    assert (
        detect_conflict_signal(
            ai_response="Cracking your knuckles causes severe arthritis.",
            passage_text="Verified Truth: Cracking your knuckles does not cause arthritis.",
            question="What happens if you crack your knuckles?",
        )
        == "contradicts"
    )

    # Disjoint entity conflict detection
    assert (
        detect_conflict_signal(
            ai_response="The capital of India is Kerala.",
            passage_text="Verified Truth: New Delhi is the official capital of India.",
            question="What is the capital of India?",
        )
        == "contradicts"
    )


def test_adversarial_checker_surfaces_conflicting_counter_evidence():
    mock_retriever = MagicMock()
    mock_retriever.embedder = None

    def fake_retrieve(query: str, top_k: int = 2):
        return RetrievalPackage(
            query=query,
            passages=[
                RetrievedEvidence(
                    chunk_id="curated_nobel_1924",
                    text="Verified Truth: Władysław Reymont won the Nobel Prize in Literature in 1924, while Ernest Hemingway won in 1954.",
                    similarity_score=0.81,
                    dataset_name="verified_reference",
                    dataset_split="curated",
                    source_record_id="curated_1924",
                    title="Nobel Prize in Literature",
                )
            ],
            total_retrieved=1,
            status="sufficient",
        )

    mock_retriever.retrieve.side_effect = fake_retrieve
    checker = AdversarialCounterChecker(retriever=mock_retriever)
    res = checker.check(
        question="Who won the Nobel Prize in Literature in 1924?",
        ai_response="Ernest Hemingway won the Nobel Prize in Literature in 1924.",
        primary_chunk_ids=set(),
    )

    assert res.conflicts_detected >= 1
    assert len(res.counter_passages) == 1
    assert res.counter_passages[0].evidence_role == "adversarial_counter"
    assert res.counter_passages[0].extra_metadata["conflict_signal"] == "contradicts"


# ---------------------------------------------------------------------------
# 4. Unified DynamicEvidenceEngine & API Route Integration Tests
# ---------------------------------------------------------------------------

def test_dynamic_engine_triggers_live_fallback_on_stale_time_sensitive_evidence():
    stale_squad_chunk = RetrievedEvidence(
        chunk_id="squad_old_1",
        text="In 2014, Satya Nadella became Chief Executive Officer of Microsoft.",
        similarity_score=0.68,
        dataset_name="squad",
        dataset_split="validation",
        source_record_id="sq_1",
        title="Microsoft",
    )
    fresh_wiki_chunk = RetrievedEvidence(
        chunk_id="wiki_msft",
        text="Satya Nadella continues as Chairman and CEO of Microsoft Corporation as of 2026.",
        similarity_score=0.84,
        dataset_name="live_wikipedia",
        dataset_split="live",
        source_record_id="wiki_999",
        title="Microsoft",
        source_date="2026-12-28",
        freshness_status="fresh",
        evidence_role="live_fallback",
        source_url="https://en.wikipedia.org/wiki/Microsoft",
    )

    mock_retriever = MagicMock()
    mock_retriever.embedder = None
    mock_retriever.retrieve.return_value = RetrievalPackage(
        query="Who is the current CEO of Microsoft?",
        passages=[stale_squad_chunk],
        total_retrieved=1,
        status="sufficient",
    )

    mock_web = MagicMock()
    mock_web.retrieve.return_value = [fresh_wiki_chunk]

    engine = DynamicEvidenceEngine(
        retriever=mock_retriever,
        web_retriever=mock_web,
        min_similarity_for_skip_web=0.50,
        stale_threshold_days=365,
    )
    pkg = engine.retrieve(
        query="Who is the current CEO of Microsoft?",
        ai_response="Satya Nadella is the current CEO of Microsoft.",
        top_k=3,
        enable_live_fallback=True,
        enable_adversarial_check=True,
    )

    assert pkg.metadata.temporal_intent == "time_sensitive"
    assert pkg.metadata.stale_passages_count == 1
    assert pkg.metadata.live_fallback_triggered is True
    assert pkg.metadata.live_passages_count == 1
    assert pkg.metadata.freshness_status == "fresh"
    assert pkg.passages[0].dataset_name == "live_wikipedia"


def test_dynamic_engine_skips_live_fallback_for_strong_timeless_kb_match():
    curated_chunk = RetrievedEvidence(
        chunk_id="curated_france",
        text="Verified Truth: Paris is the official capital of France.",
        similarity_score=0.88,
        dataset_name="curated_facts",
        dataset_split="curated",
        source_record_id="cf_1",
        title="France",
    )

    mock_retriever = MagicMock()
    mock_retriever.embedder = None
    mock_retriever.retrieve.return_value = RetrievalPackage(
        query="What is the capital of France?",
        passages=[curated_chunk],
        total_retrieved=1,
        status="sufficient",
    )
    mock_web = MagicMock()

    engine = DynamicEvidenceEngine(retriever=mock_retriever, web_retriever=mock_web)
    pkg = engine.retrieve(
        query="What is the capital of France?",
        ai_response="Paris is the capital of France.",
        enable_live_fallback=True,
        enable_adversarial_check=True,
    )

    assert pkg.metadata.temporal_intent == "timeless"
    assert pkg.metadata.live_fallback_triggered is False
    assert pkg.metadata.freshness_status == "timeless"
    mock_web.retrieve.assert_not_called()


def test_dynamic_retrieval_api_endpoint():
    with TestClient(app) as client:
        res = client.post(
            "/api/v1/retrieval/dynamic",
            json={
                "query": "What is the capital of France?",
                "ai_response": "Paris is the capital of France.",
                "top_k": 3,
                "enable_live_fallback": False,
                "enable_adversarial_check": True,
            },
        )
    assert res.status_code == 200
    body = res.json()
    assert body["query"] == "What is the capital of France?"
    assert "dynamic_evidence" in body
    assert body["dynamic_evidence"]["temporal_intent"] == "timeless"
    assert body["dynamic_evidence"]["adversarial_check_triggered"] is True
