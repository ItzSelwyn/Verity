"""
api/routes/retrieval.py — HTTP route handlers for semantic retrieval & knowledge base.

Endpoints:
  POST /api/v1/retrieval/query   — Retrieve relevant reference passages for a question/claim
  GET  /api/v1/retrieval/status  — Inspect knowledge base status and indexed chunk count
"""

from fastapi import APIRouter, status
from app.schemas.retrieval import (
    RetrievalQueryRequest,
    RetrievalQueryResponse,
    EvidencePassageItem,
    DynamicRetrievalRequest,
    DynamicRetrievalResponse,
    DynamicEvidenceReportSchema,
)
from app.rag.dynamic_retrieval import DynamicEvidenceEngine, get_dynamic_evidence_engine
from app.rag.retriever import SemanticRetriever
from app.rag.vector_store import ChromaVectorStore
from app.core.config import EMBEDDING_MODEL_NAME, CHROMA_COLLECTION_NAME

router = APIRouter(prefix="/retrieval", tags=["Reference Knowledge Base"])

_retriever_instance = None


def get_retriever() -> SemanticRetriever:
    """Lazy initialization of the SemanticRetriever."""
    global _retriever_instance
    if _retriever_instance is None:
        _retriever_instance = SemanticRetriever()
    return _retriever_instance


@router.post(
    "/query",
    response_model=RetrievalQueryResponse,
    summary="Semantic retrieval of reference evidence",
)
def query_reference_evidence(request: RetrievalQueryRequest):
    """
    Search the ChromaDB reference knowledge base for the most semantically relevant
    passages supporting or contradicting the query.
    """
    retriever = get_retriever()
    pkg = retriever.retrieve(
        query=request.query,
        top_k=request.top_k,
        dataset_filter=request.dataset_filter,
    )

    items = [
        EvidencePassageItem(
            chunk_id=p.chunk_id,
            text=p.text,
            similarity_score=p.similarity_score,
            dataset_name=p.dataset_name,
            dataset_split=p.dataset_split,
            source_record_id=p.source_record_id,
            title=p.title,
            category=p.category,
            chunk_index=p.chunk_index,
            content_type=p.content_type,
            source_date=p.source_date,
            freshness_status=p.freshness_status,
            evidence_role=p.evidence_role,
            source_url=p.source_url,
            extra_metadata=p.extra_metadata,
        )
        for p in pkg.passages
    ]

    return RetrievalQueryResponse(
        query=pkg.query,
        total_retrieved=pkg.total_retrieved,
        status=pkg.status,
        passages=items,
    )


@router.post(
    "/dynamic",
    response_model=DynamicRetrievalResponse,
    summary="Dynamic Evidence & Freshness retrieval (Temporal Decay + Live Web + Adversarial Counter-Check)",
)
def dynamic_evidence_retrieval(request: DynamicRetrievalRequest):
    """
    Execute multi-stage dynamic retrieval combining ChromaDB vector search,
    temporal freshness tracking, live Wikipedia/Web fallback, and adversarial
    counter-evidence probing.
    """
    engine = get_dynamic_evidence_engine()
    pkg = engine.retrieve(
        query=request.query,
        ai_response=request.ai_response,
        top_k=request.top_k,
        enable_live_fallback=request.enable_live_fallback,
        enable_adversarial_check=request.enable_adversarial_check,
    )

    items = [
        EvidencePassageItem(
            chunk_id=p.chunk_id,
            text=p.text,
            similarity_score=p.similarity_score,
            dataset_name=p.dataset_name,
            dataset_split=p.dataset_split,
            source_record_id=p.source_record_id,
            title=p.title,
            category=p.category,
            chunk_index=p.chunk_index,
            content_type=p.content_type,
            source_date=p.source_date,
            freshness_status=p.freshness_status,
            evidence_role=p.evidence_role,
            source_url=p.source_url,
            extra_metadata=p.extra_metadata,
        )
        for p in pkg.passages
    ]

    meta = pkg.metadata
    return DynamicRetrievalResponse(
        query=pkg.query,
        total_retrieved=pkg.total_retrieved,
        status=pkg.status,
        dynamic_evidence=DynamicEvidenceReportSchema(
            temporal_intent=meta.temporal_intent,
            temporal_reason=meta.temporal_reason,
            freshness_status=meta.freshness_status,
            freshness_warning=meta.freshness_warning,
            stale_passages_count=meta.stale_passages_count,
            live_fallback_triggered=meta.live_fallback_triggered,
            live_fallback_reason=meta.live_fallback_reason,
            live_passages_count=meta.live_passages_count,
            adversarial_check_triggered=meta.adversarial_check_triggered,
            counter_queries=meta.counter_queries,
            counter_evidence_found=meta.counter_evidence_found,
            counter_conflicts_detected=meta.counter_conflicts_detected,
            adversarial_summary=meta.adversarial_summary,
        ),
        passages=items,
    )


@router.get(
    "/status",
    summary="Knowledge Base Status",
)
def get_knowledge_base_status():
    """Return status of the ChromaDB reference knowledge base collection."""
    store = ChromaVectorStore()
    count = store.count()
    return {
        "status": "online",
        "collection_name": CHROMA_COLLECTION_NAME,
        "embedding_model": EMBEDDING_MODEL_NAME,
        "total_chunks_indexed": count,
    }
