"""
dynamic_retrieval.py — Unified Dynamic Evidence & Freshness Engine for Verity.

Coordinates:
  1. Primary ChromaDB semantic retrieval (`SemanticRetriever`).
  2. Temporal Knowledge Decay classification & staleness warnings (`freshness.py`).
  3. Automatic Live Wikipedia / Web Fallback when evidence is missing, weak, or stale (`web_retriever.py`).
  4. Adversarial Counter-Evidence ("Devil's Advocate") probing (`adversarial.py`).
"""

from dataclasses import dataclass, field
from typing import List, Optional, Set

from app.core.config import (
    ENABLE_ADVERSARIAL_CHECK,
    ENABLE_LIVE_WEB_FALLBACK,
    FRESHNESS_STALE_DAYS,
    MIN_PRIMARY_SIMILARITY_FOR_SKIP_WEB,
)
from app.rag.adversarial import AdversarialCounterChecker, CounterEvidenceResult
from app.rag.freshness import assess_evidence_freshness, classify_temporal_intent
from app.rag.retriever import RetrievedEvidence, SemanticRetriever, get_semantic_retriever
from app.rag.web_retriever import LiveWebRetriever


@dataclass
class DynamicEvidenceMetadata:
    """Telemetry describing temporal freshness, live fallback, and adversarial checks."""
    temporal_intent: str = "timeless"
    temporal_reason: str = ""
    freshness_status: str = "timeless"
    freshness_warning: Optional[str] = None
    stale_passages_count: int = 0
    live_fallback_triggered: bool = False
    live_fallback_reason: Optional[str] = None
    live_passages_count: int = 0
    adversarial_check_triggered: bool = False
    counter_queries: List[str] = field(default_factory=list)
    counter_evidence_found: int = 0
    counter_conflicts_detected: int = 0
    adversarial_summary: str = ""


@dataclass
class DynamicRetrievalPackage:
    """Complete evidence bundle returned by the Dynamic Evidence & Freshness Engine."""
    query: str
    passages: List[RetrievedEvidence]
    total_retrieved: int
    status: str  # "sufficient" | "insufficient_evidence"
    metadata: DynamicEvidenceMetadata


class DynamicEvidenceEngine:
    """
    Combines ChromaDB vector retrieval, Temporal Knowledge Decay tracking,
    Live Wikipedia/Web fallback, and Adversarial Counter-Evidence probing.
    """

    def __init__(
        self,
        retriever: Optional[SemanticRetriever] = None,
        web_retriever: Optional[LiveWebRetriever] = None,
        adversarial_checker: Optional[AdversarialCounterChecker] = None,
        min_similarity_for_skip_web: float = MIN_PRIMARY_SIMILARITY_FOR_SKIP_WEB,
        stale_threshold_days: int = FRESHNESS_STALE_DAYS,
    ):
        self.retriever = retriever or get_semantic_retriever()
        self.web_retriever = web_retriever or LiveWebRetriever(embedder=self.retriever.embedder)
        self.adversarial_checker = adversarial_checker or AdversarialCounterChecker(
            retriever=self.retriever,
            web_retriever=self.web_retriever,
        )
        self.min_similarity_for_skip_web = min_similarity_for_skip_web
        self.stale_threshold_days = stale_threshold_days

    def retrieve(
        self,
        query: str,
        ai_response: Optional[str] = None,
        top_k: int = 3,
        enable_live_fallback: bool = ENABLE_LIVE_WEB_FALLBACK,
        enable_adversarial_check: bool = ENABLE_ADVERSARIAL_CHECK,
    ) -> DynamicRetrievalPackage:
        """
        Execute dynamic multi-stage retrieval with freshness assessment, live
        fallback, and adversarial counter-checking.
        """
        cleaned_query = (query or "").strip()
        temporal = classify_temporal_intent(cleaned_query)

        if not cleaned_query:
            return DynamicRetrievalPackage(
                query=query,
                passages=[],
                total_retrieved=0,
                status="insufficient_evidence",
                metadata=DynamicEvidenceMetadata(
                    temporal_intent=temporal.label,
                    temporal_reason=temporal.reason,
                    freshness_status="insufficient",
                ),
            )

        # 1. Primary local ChromaDB retrieval
        primary_pkg = self.retriever.retrieve(query=cleaned_query, top_k=top_k)
        primary_passages = list(primary_pkg.passages)

        # 2. Assess temporal freshness of local passages
        stale_warnings: List[str] = []
        stale_count = 0
        for p in primary_passages:
            assessment = assess_evidence_freshness(
                question=cleaned_query,
                dataset_name=p.dataset_name,
                extra_metadata=p.extra_metadata,
                stale_threshold_days=self.stale_threshold_days,
            )
            p.source_date = assessment.source_date
            p.freshness_status = assessment.freshness_status
            p.evidence_role = "primary"
            if assessment.freshness_status == "stale":
                stale_count += 1
                if assessment.warning and assessment.warning not in stale_warnings:
                    stale_warnings.append(assessment.warning)

        best_primary_sim = max((p.similarity_score for p in primary_passages), default=0.0)
        needs_live_because_missing = (len(primary_passages) == 0) or (
            best_primary_sim < self.min_similarity_for_skip_web
        )
        needs_live_because_stale = temporal.is_time_sensitive and (
            stale_count == len(primary_passages) or stale_count > 0
        )

        # 3. Trigger Live Wikipedia / Web Fallback when local KB is insufficient or stale
        live_passages: List[RetrievedEvidence] = []
        live_triggered = False
        live_reason: Optional[str] = None

        if enable_live_fallback and (needs_live_because_missing or needs_live_because_stale):
            live_triggered = True
            if needs_live_because_stale:
                live_reason = (
                    f"Time-sensitive query hit {stale_count} stale local benchmark passage(s); "
                    "queried live Wikipedia/Web for fresh evidence."
                )
            elif len(primary_passages) == 0:
                live_reason = "Local knowledge base returned no matches above threshold; queried live Wikipedia/Web."
            else:
                live_reason = (
                    f"Top local KB similarity ({best_primary_sim:.2f}) fell below threshold "
                    f"({self.min_similarity_for_skip_web:.2f}); queried live Wikipedia/Web."
                )
            live_passages = self.web_retriever.retrieve(
                question=cleaned_query,
                top_k=max(2, top_k),
                evidence_role="live_fallback",
            )

        # 4. Merge primary + live passages (prioritize fresh live evidence when primary is stale)
        combined: List[RetrievedEvidence] = []
        seen_ids: Set[str] = set()
        ordered_sources = (live_passages + primary_passages) if (needs_live_because_stale and live_passages) else (primary_passages + live_passages)
        for p in ordered_sources:
            if p.chunk_id in seen_ids:
                continue
            seen_ids.add(p.chunk_id)
            combined.append(p)

        # 5. Run Adversarial Counter-Check ("Devil's Advocate") if AI response is supplied
        counter_res = CounterEvidenceResult()
        adversarial_triggered = False
        if enable_adversarial_check and ai_response and ai_response.strip():
            adversarial_triggered = True
            counter_res = self.adversarial_checker.check(
                question=cleaned_query,
                ai_response=ai_response.strip(),
                primary_chunk_ids={p.chunk_id for p in combined},
                enable_live_fallback=enable_live_fallback and (needs_live_because_missing or needs_live_because_stale),
                max_probes=1 if best_primary_sim >= 0.72 else 2,
            )
            for cp in counter_res.counter_passages:
                if cp.chunk_id not in seen_ids:
                    seen_ids.add(cp.chunk_id)
                    combined.append(cp)

        # 6. Compute overall freshness summary
        has_fresh_live = any(p.freshness_status == "fresh" for p in combined)
        if not combined:
            overall_freshness = "insufficient"
            freshness_warning = (
                stale_warnings[0]
                if stale_warnings
                else (
                    "No sufficient local or live evidence found for this query."
                    if live_triggered
                    else None
                )
            )
        elif has_fresh_live:
            overall_freshness = "fresh"
            freshness_warning = (
                f"{stale_warnings[0]} Supplemented with {len(live_passages)} live reference passage(s)."
                if stale_warnings and live_passages
                else None
            )
        elif stale_count > 0:
            overall_freshness = "stale"
            freshness_warning = stale_warnings[0] if stale_warnings else None
        elif temporal.is_time_sensitive:
            overall_freshness = "fresh"
            freshness_warning = None
        else:
            overall_freshness = "timeless"
            freshness_warning = None

        metadata = DynamicEvidenceMetadata(
            temporal_intent=temporal.label,
            temporal_reason=temporal.reason,
            freshness_status=overall_freshness,
            freshness_warning=freshness_warning,
            stale_passages_count=stale_count,
            live_fallback_triggered=live_triggered,
            live_fallback_reason=live_reason,
            live_passages_count=len(live_passages),
            adversarial_check_triggered=adversarial_triggered,
            counter_queries=counter_res.counter_queries,
            counter_evidence_found=len(counter_res.counter_passages),
            counter_conflicts_detected=counter_res.conflicts_detected,
            adversarial_summary=counter_res.summary,
        )

        status = "sufficient" if combined else "insufficient_evidence"
        return DynamicRetrievalPackage(
            query=cleaned_query,
            passages=combined[: max(top_k + 3, 6)],
            total_retrieved=len(combined[: max(top_k + 3, 6)]),
            status=status,
            metadata=metadata,
        )


_DYNAMIC_ENGINE_INSTANCE: Optional[DynamicEvidenceEngine] = None


def get_dynamic_evidence_engine() -> DynamicEvidenceEngine:
    """Singleton provider for the DynamicEvidenceEngine."""
    global _DYNAMIC_ENGINE_INSTANCE
    if _DYNAMIC_ENGINE_INSTANCE is None:
        _DYNAMIC_ENGINE_INSTANCE = DynamicEvidenceEngine()
    return _DYNAMIC_ENGINE_INSTANCE
