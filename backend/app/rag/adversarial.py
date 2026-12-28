"""
adversarial.py — Adversarial Counter-Evidence Engine ("Devil's Advocate") for Verity.

Reduces RAG confirmation bias by decoupling the candidate AI response's asserted
entities from the question constraints and actively probing both ChromaDB and
(optionally) live sources for contradicting or debunking evidence.
"""

import re
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Set

from app.agents.text_utils import (
    clean_reference_passage,
    extract_content_tokens,
    extract_proper_entities,
    extract_years_and_numbers,
    has_negation_polarity,
    split_sentences,
)
from app.rag.retriever import RetrievedEvidence, SemanticRetriever
from app.rag.web_retriever import LiveWebRetriever


@dataclass
class CounterEvidenceResult:
    """Output produced by the Adversarial Counter-Evidence Engine."""
    counter_queries: List[str] = field(default_factory=list)
    counter_passages: List[RetrievedEvidence] = field(default_factory=list)
    conflicts_detected: int = 0
    summary: str = "Adversarial counter-check skipped."


def build_counter_queries(question: str, ai_response: str, max_queries: int = 3) -> List[str]:
    """
    Construct targeted "Devil's Advocate" queries designed to surface
    disconfirming evidence or alternative ground-truth entities rather than
    merely echoing the candidate's claims.
    """
    q = (question or "").strip()
    resp = (ai_response or "").strip()
    if not q or not resp:
        return []

    q_tokens = extract_content_tokens(q)
    r_tokens = extract_content_tokens(resp)
    q_entities = extract_proper_entities(q)
    r_entities = extract_proper_entities(resp, exclude_tokens=q_tokens)
    q_nums = extract_years_and_numbers(q)
    r_nums = extract_years_and_numbers(resp)

    queries: List[str] = []

    # 1. Decoupled Slot Probe: Ask for the question's ground-truth slot WITHOUT the AI's asserted entity
    novel_entities = r_entities - q_entities
    if novel_entities or (r_tokens - q_tokens):
        slot_terms = [t for t in sorted(q_tokens, key=lambda w: (-len(w), w)) if t not in q_nums][:5]
        year_terms = sorted(q_nums)[:2]
        decoupled = " ".join(slot_terms + year_terms + ["verified fact"])
        if decoupled.strip():
            queries.append(decoupled.strip())

    # 2. Skeptic / Misconception Probe targeting the AI response's asserted entity or numbers
    asserted_anchors = sorted(novel_entities, key=lambda w: (-len(w), w))[:2]
    if not asserted_anchors:
        asserted_anchors = sorted(r_tokens - q_tokens, key=lambda w: (-len(w), w))[:2]
    if asserted_anchors:
        topic_anchors = sorted(q_tokens, key=lambda w: (-len(w), w))[:3]
        num_anchors = sorted(r_nums)[:1]
        skeptic_probe = " ".join(asserted_anchors + topic_anchors + num_anchors + ["misconception false"])
        queries.append(skeptic_probe.strip())

    # 3. Direct Claim Assertion Probe (first substantive sentence if distinct from question)
    first_sent = split_sentences(resp)[0] if split_sentences(resp) else resp
    if first_sent and first_sent.lower() != q.lower():
        queries.append(first_sent[:220])

    # Deduplicate preserving order
    unique: List[str] = []
    seen: Set[str] = set()
    for item in queries:
        norm = re.sub(r"\s+", " ", item.lower()).strip()
        if norm and norm not in seen:
            seen.add(norm)
            unique.append(item)
    return unique[:max_queries]


def detect_conflict_signal(
    ai_response: str,
    passage_text: str,
    question: str = "",
) -> str:
    """
    Inspect whether a candidate counter-passage surfaces a potential factual
    conflict against the AI response.

    Returns
    -------
    str
        "contradicts" | "supports" | "neutral"
    """
    clean_ref = clean_reference_passage(passage_text)
    if not clean_ref or not ai_response:
        return "neutral"

    q_tokens = extract_content_tokens(question)
    r_tokens = extract_content_tokens(ai_response) - q_tokens
    ref_tokens = extract_content_tokens(clean_ref) - q_tokens

    r_entities = extract_proper_entities(ai_response, exclude_tokens=q_tokens)
    ref_entities = extract_proper_entities(clean_ref, exclude_tokens=q_tokens)

    r_years = extract_years_and_numbers(ai_response) - extract_years_and_numbers(question)
    ref_years = extract_years_and_numbers(clean_ref)

    # Check shared topical anchor (either shared question entities/tokens or high entity context)
    resp_sents = split_sentences(ai_response)
    ref_sents = split_sentences(clean_ref)

    # 1. Negation polarity conflict on overlapping core concepts
    for rs in resp_sents:
        rs_toks = extract_content_tokens(rs) - q_tokens
        rs_neg = has_negation_polarity(rs)
        for ref_s in ref_sents:
            ref_toks = extract_content_tokens(ref_s)
            shared = rs_toks.intersection(ref_toks)
            if shared and (len(shared) >= 2 or any(len(w) >= 5 for w in shared)):
                if rs_neg != has_negation_polarity(ref_s):
                    return "contradicts"

    # 2. Contrastive clause & disjoint entity conflict checks
    contrast_parts = re.split(r"\b(?:while|whereas|unlike|instead of|although)\b", clean_ref, flags=re.IGNORECASE)
    primary_ref = contrast_parts[0]
    contrast_ref = " ".join(contrast_parts[1:]) if len(contrast_parts) > 1 else ""

    primary_entities = extract_proper_entities(primary_ref, exclude_tokens=q_tokens)
    contrast_entities = extract_proper_entities(contrast_ref, exclude_tokens=q_tokens)
    if contrast_entities and r_entities.intersection(contrast_entities) and not r_entities.intersection(primary_entities):
        return "contradicts"

    if r_entities and ref_entities and not r_entities.intersection(ref_entities):
        all_q_overlap = extract_content_tokens(clean_ref).intersection(q_tokens)
        if q_tokens and len(all_q_overlap) >= max(1, min(2, len(q_tokens))):
            return "contradicts"

    # 3. Conflicting years for the same asserted entity (keep all response years intact)
    r_all_years = extract_years_and_numbers(ai_response)
    if r_all_years and contrast_ref:
        contrast_years = extract_years_and_numbers(contrast_ref)
        if contrast_years and r_entities.intersection(contrast_entities) and not r_all_years.intersection(contrast_years):
            return "contradicts"
    if r_years and ref_years and not r_years.intersection(ref_years):
        if r_entities.intersection(ref_entities):
            return "contradicts"

    overlap = r_tokens.intersection(ref_tokens)
    if overlap and len(overlap) >= max(2, len(r_tokens) * 0.5):
        return "supports"

    return "neutral"


class AdversarialCounterChecker:
    """
    Runs "Devil's Advocate" counter-evidence retrieval against ChromaDB and
    optional live sources to uncover contradictions missed by single-pass RAG.
    """

    def __init__(
        self,
        retriever: Optional[SemanticRetriever] = None,
        web_retriever: Optional[LiveWebRetriever] = None,
    ):
        self.retriever = retriever
        self.web_retriever = web_retriever

    def check(
        self,
        question: str,
        ai_response: str,
        primary_chunk_ids: Optional[Set[str]] = None,
        enable_live_fallback: bool = False,
        top_k_per_query: int = 2,
        max_probes: Optional[int] = None,
        web_fallback_fn: Optional[Callable[[str, str], List[RetrievedEvidence]]] = None,
    ) -> CounterEvidenceResult:
        """
        Execute adversarial counter-queries and tag retrieved passages with
        `evidence_role='adversarial_counter'` and conflict signals.
        """
        queries = build_counter_queries(question, ai_response)
        if max_probes is not None and max_probes > 0:
            queries = queries[:max_probes]
        if not queries:
            return CounterEvidenceResult(
                counter_queries=[],
                counter_passages=[],
                conflicts_detected=0,
                summary="No factual assertions found to probe with adversarial counter-queries.",
            )

        primary_ids = primary_chunk_ids or set()
        candidates: List[RetrievedEvidence] = []
        seen_ids: Set[str] = set()

        if self.retriever is not None:
            for cq in queries:
                try:
                    pkg = self.retriever.retrieve(query=cq, top_k=top_k_per_query)
                    for p in pkg.passages:
                        conflict = detect_conflict_signal(ai_response, p.text, question)
                        # Skip duplicates already in primary evidence unless they expose an active conflict
                        if p.chunk_id in primary_ids and conflict != "contradicts":
                            continue
                        if p.chunk_id in seen_ids:
                            continue
                        seen_ids.add(p.chunk_id)

                        tagged = RetrievedEvidence(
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
                            evidence_role="adversarial_counter",
                            source_url=p.source_url,
                            extra_metadata={
                                **p.extra_metadata,
                                "counter_query": cq,
                                "conflict_signal": conflict,
                            },
                        )
                        candidates.append(tagged)
                except Exception:
                    continue

        # Optional live counter-check if local KB yielded zero counter passages
        if not candidates and enable_live_fallback and (self.web_retriever is not None or web_fallback_fn is not None):
            counter_q = queries[0]
            try:
                live_hits = (
                    web_fallback_fn(question, counter_q)
                    if web_fallback_fn is not None
                    else self.web_retriever.retrieve(
                        question=question,
                        query_override=counter_q,
                        top_k=2,
                        evidence_role="adversarial_counter",
                    )
                )
                for p in live_hits:
                    if p.chunk_id in primary_ids or p.chunk_id in seen_ids:
                        continue
                    seen_ids.add(p.chunk_id)
                    conflict = detect_conflict_signal(ai_response, p.text, question)
                    p.evidence_role = "adversarial_counter"
                    p.extra_metadata = {
                        **p.extra_metadata,
                        "counter_query": counter_q,
                        "conflict_signal": conflict,
                    }
                    candidates.append(p)
            except Exception:
                pass

        # Prioritize passages exposing conflicts, then highest similarity
        candidates.sort(
            key=lambda p: (
                1 if p.extra_metadata.get("conflict_signal") == "contradicts" else 0,
                p.similarity_score,
            ),
            reverse=True,
        )
        top_counter = candidates[:3]
        conflicts = sum(
            1 for p in top_counter if p.extra_metadata.get("conflict_signal") == "contradicts"
        )

        if conflicts > 0:
            summary = (
                f"Devil's Advocate probe ran {len(queries)} counter-query(ies) and surfaced "
                f"{conflicts} conflicting passage(s) challenging claims in the response."
            )
        elif top_counter:
            summary = (
                f"Devil's Advocate probe ran {len(queries)} counter-query(ies) across "
                f"{len(top_counter)} additional passage(s); no new contradiction detected."
            )
        else:
            summary = (
                f"Devil's Advocate probe ran {len(queries)} counter-query(ies); primary evidence already covers top matches."
            )

        return CounterEvidenceResult(
            counter_queries=queries,
            counter_passages=top_counter,
            conflicts_detected=conflicts,
            summary=summary,
        )
