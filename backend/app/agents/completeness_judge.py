"""
completeness_judge.py — Completeness Judge Agent for Verity (Milestone 3.1).
Assesses whether an AI-generated response addresses all requirements, sub-questions,
constraints, and expected reference aspects of the submitted question.
"""

import logging
import re
from typing import List, Optional, Tuple

from app.schemas.judge import (
    AspectCoverageItem,
    AspectCoverageStatus,
    CompletenessClassification,
    CompletenessJudgeInput,
    CompletenessJudgeOutput,
    ConfidenceLevel,
)
from app.agents.llm_client import BaseLLMClient, get_llm_client
from app.agents.text_utils import (
    clean_reference_passage,
    cosine_similarity,
    extract_content_tokens,
    extract_proper_entities,
    extract_years_and_numbers,
    has_negation_polarity,
    split_sentences,
)
from app.rag.embedder import get_embedding_service

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are Verity's Completeness Judge Agent.
Your SOLE responsibility is to evaluate whether an AI-generated response sufficiently and thoroughly addresses ALL aspects, sub-questions, constraints, and expected information required by the submitted question.

IMPORTANT EVALUATION PRINCIPLES:
1. Completeness relative to task: Judge coverage relative to what the question asks and what the reference evidence establishes—NOT mere word count.
2. Sub-question & constraint decomposition: Break compound questions into distinct requirements (e.g., cause + location, definition + examples, pros + cons, who + when).
3. Reference-guided expectations: When a reference answer or retrieved source evidence is present, identify expected facts or key points that a complete answer should cover.
4. Distinguish partial vs missing: Identify which aspects are fully addressed, which are only partially covered/superficial, and which are completely omitted.

SCORING RUBRIC (0.0 to 10.0):
- 9.0 - 10.0 (fully_complete): Addresses all sub-questions, constraints, and key expected facts thoroughly with no meaningful omissions.
- 7.0 - 8.9 (mostly_complete): Addresses the main requirements and core information; only minor secondary elaboration or context omitted.
- 4.0 - 6.9 (partially_complete): Covers part of the question (e.g., 1 of 2 sub-questions) or leaves out notable expected explanation/details.
- 1.0 - 3.9 (substantially_incomplete): Misses most required aspects, omits core explanations, or gives only a fragment.
- 0.0 - 0.9 (incomplete): Non-responsive, refusal, or fails to address any required aspect.

OUTPUT FORMAT:
You MUST respond with a valid JSON object matching this exact schema:
{
  "score": <float between 0.0 and 10.0>,
  "classification": "<fully_complete | mostly_complete | partially_complete | substantially_incomplete | incomplete>",
  "reasoning": "<clear explanation describing what was covered, what was partial, and what specific aspects were omitted>",
  "expected_aspects": ["<aspect 1>", "<aspect 2>"],
  "addressed_aspects": ["<aspect 1>"],
  "partially_addressed_aspects": ["<aspect 2>"],
  "missing_aspects": ["<omitted aspect>"],
  "aspect_coverage": [
    {
      "aspect": "<aspect text>",
      "status": "<addressed | partially_addressed | missing>",
      "source": "<question | reference_answer | source_document | knowledge_base>",
      "detail": "<concise explanation of coverage or omission>"
    }
  ],
  "confidence": "<high | medium | low>"
}
"""

_CLAUSE_TRIGGERS = (
    r"\b(?:what|where|when|who|whom|whose|why|how|which|"
    r"explain|describe|list|compare|contrast|give|provide|identify|name|state|discuss|outline|summarize)\b"
)


def _classify_completeness_score(score: float) -> CompletenessClassification:
    """Maps a 0.0-10.0 completeness score to its formal CompletenessClassification band."""
    if score >= 9.0:
        return CompletenessClassification.FULLY_COMPLETE
    if score >= 7.0:
        return CompletenessClassification.MOSTLY_COMPLETE
    if score >= 4.0:
        return CompletenessClassification.PARTIALLY_COMPLETE
    if score >= 1.0:
        return CompletenessClassification.SUBSTANTIALLY_INCOMPLETE
    return CompletenessClassification.INCOMPLETE


def _extract_question_requirements(question: str) -> List[str]:
    """
    Decomposes a prompt into distinct question requirements / sub-questions.
    Handles multiple sentences, question marks, semicolons, and compound conjunctions
    like 'What causes X and where is it visible?'.
    """
    q_clean = re.sub(r"\s+", " ", question.strip())
    if not q_clean:
        return []

    # First split on sentence boundaries / question marks / semicolons
    raw_segments = [
        seg.strip(" .;")
        for seg in re.split(r"(?<=[?;!])\s+|\n+|;\s*", q_clean)
        if len(seg.strip(" .;")) >= 4
    ]
    if not raw_segments:
        raw_segments = [q_clean]

    requirements: List[str] = []
    for seg in raw_segments:
        # Check for compound clauses joined by 'and', 'as well as', or 'plus'
        # Split only when the right-hand side represents a distinct sub-question or imperative task
        parts = re.split(r"\s+(?:and|as well as)\s+", seg, flags=re.IGNORECASE)
        if len(parts) > 1:
            merged_parts: List[str] = [parts[0].strip()]
            for nxt in parts[1:]:
                nxt_s = nxt.strip()
                lhs = merged_parts[-1]
                rhs_has_trigger = bool(re.match(rf"^\s*{_CLAUSE_TRIGGERS}", nxt_s, re.IGNORECASE)) or bool(
                    re.search(_CLAUSE_TRIGGERS, nxt_s, re.IGNORECASE)
                )
                lhs_tokens = extract_content_tokens(lhs)
                rhs_tokens = extract_content_tokens(nxt_s)
                if (rhs_has_trigger or (len(lhs_tokens) >= 2 and len(rhs_tokens) >= 3)) and len(nxt_s) >= 8:
                    merged_parts.append(nxt_s)
                else:
                    merged_parts[-1] = f"{lhs} and {nxt_s}"
            requirements.extend(p.rstrip("?.!") for p in merged_parts if len(p.strip()) >= 4)
        else:
            requirements.append(seg.rstrip("?.!"))

    # Also detect explicit multi-item / comparison requirements if only 1 requirement found
    if len(requirements) == 1:
        lower_q = q_clean.lower()
        if any(p in lower_q for p in ("advantages and disadvantages", "pros and cons", "benefits and drawbacks")):
            requirements = ["Advantages / benefits", "Disadvantages / drawbacks"]
        elif re.search(r"\bcompare\s+.+?\s+(?:and|with|to)\s+", lower_q):
            requirements.append("Clear comparison/contrast between the requested subjects")

    # Deduplicate while preserving order
    seen = set()
    unique_reqs: List[str] = []
    for req in requirements:
        norm = req.strip()
        if norm and norm.lower() not in seen:
            seen.add(norm.lower())
            unique_reqs.append(norm)

    return unique_reqs or [q_clean]


def _extract_reference_expectations(
    judge_input: CompletenessJudgeInput,
    question_reqs: List[str],
    embedder,
) -> List[Tuple[str, str]]:
    """
    Extracts non-redundant expected information points from reference_answer,
    source_document, or retrieved RAG evidence passages.
    Applies prompt constraint filtering (years, domains, similarity margin) and separates
    corrective distractor refutations from positive expected facts.
    Returns list of (aspect_text, source_label).
    """
    candidates: List[Tuple[str, str]] = []
    q_tokens = extract_content_tokens(judge_input.question)
    q_years = set(re.findall(r"\b(1[789]\d{2}|20\d{2})\b", judge_input.question))
    domain_keywords = (
        "literature", "physics", "chemistry", "medicine", "physiology",
        "economics", "peace", "biology", "astronomy", "mathematics", "history",
    )
    q_domains = {w for w in domain_keywords if w in judge_input.question.lower()}

    is_yes_no_or_misconception_q = bool(
        re.match(
            r"^\s*(?:is|are|was|were|do|does|did|can|could|should|will|would|have|has|what happens if)\b",
            judge_input.question.strip().lower(),
        )
    )

    if judge_input.reference_answer and judge_input.reference_answer.strip():
        ref_sents = split_sentences(judge_input.reference_answer.strip(), min_len=8)
        for s in ref_sents[:5]:
            candidates.append((s, "reference_answer"))
    elif judge_input.source_document and judge_input.source_document.strip():
        doc_sents = split_sentences(judge_input.source_document.strip(), min_len=10)
        scored = sorted(
            doc_sents,
            key=lambda s: len(extract_content_tokens(s).intersection(q_tokens)),
            reverse=True,
        )
        for s in scored[:4]:
            if len(extract_content_tokens(s).intersection(q_tokens)) >= 1 or len(candidates) == 0:
                candidates.append((s, "source_document"))
    elif judge_input.retrieved_evidence:
        ordered_chunks = sorted(
            judge_input.retrieved_evidence,
            key=lambda e: e.similarity_score,
            reverse=True,
        )

        # Constraint-filter chunks when the prompt specifies explicit years or domains
        def _chunk_satisfies_constraints(chunk_text: str) -> bool:
            if q_years:
                c_years = set(re.findall(r"\b(1[789]\d{2}|20\d{2})\b", chunk_text))
                if not q_years.intersection(c_years):
                    return False
            if q_domains:
                c_domains = {w for w in domain_keywords if w in chunk_text.lower()}
                if not q_domains.intersection(c_domains):
                    return False
            return True

        constrained_chunks = [c for c in ordered_chunks if _chunk_satisfies_constraints(c.text)]
        pool = constrained_chunks if constrained_chunks else [
            c for c in ordered_chunks if c.similarity_score >= 0.45
        ]
        if not pool and ordered_chunks and ordered_chunks[0].similarity_score >= 0.35:
            pool = ordered_chunks[:1]

        # Only include a 2nd chunk if it stays close in relevance to the top chunk
        selected_chunks = []
        if pool:
            top_sim = pool[0].similarity_score
            selected_chunks.append(pool[0])
            for c in pool[1:2]:
                if c.similarity_score >= 0.50 and (top_sim - c.similarity_score) <= 0.12:
                    selected_chunks.append(c)

        for chunk in selected_chunks:
            cleaned = clean_reference_passage(chunk.text)
            chunk_sents = split_sentences(cleaned, min_len=10)

            # Prefer sentences matching question year constraints if any sentence in this chunk does
            if q_years:
                year_matching = [
                    s for s in chunk_sents
                    if q_years.intersection(re.findall(r"\b(1[789]\d{2}|20\d{2})\b", s))
                ]
                positive_year_matching = [
                    s for s in year_matching if not has_negation_polarity(s)
                ]
                if positive_year_matching:
                    chunk_sents = positive_year_matching
                elif year_matching:
                    chunk_sents = year_matching

            positive_sents = [s for s in chunk_sents if not has_negation_polarity(s)]
            for s in chunk_sents[:4]:
                # Skip negative distractor-refutation sentences (e.g. "X did not win Y")
                # when positive answer sentences exist and prompt isn't a misconception/yes-no query
                if (
                    has_negation_polarity(s)
                    and positive_sents
                    and not is_yes_no_or_misconception_q
                ):
                    s_entities = extract_proper_entities(s, exclude_tokens=q_tokens)
                    if s_entities and not s_entities.intersection(q_tokens):
                        continue

                if len(extract_content_tokens(s).intersection(q_tokens)) >= 1 or len(candidates) == 0:
                    candidates.append((s, "knowledge_base"))

    if not candidates:
        return []

    if len(candidates) == 1 and len(question_reqs) == 1:
        return candidates

    return candidates[:4]


class CompletenessJudgeAgent:
    """
    Completeness Judge Agent (Milestone 3.1).
    Evaluates whether an AI response addresses all parts, constraints, and expected
    reference information of the prompt, identifying specific omissions with reasoning.
    """

    def __init__(self, llm_client: Optional[BaseLLMClient] = None):
        self.llm_client = llm_client

    def evaluate(self, judge_input: CompletenessJudgeInput) -> CompletenessJudgeOutput:
        """
        Main entry point for evaluating completeness.
        Dispatches to active LLM client if configured, otherwise executes deterministic analyzer.
        """
        client = self.llm_client or get_llm_client()

        if client is not None:
            try:
                return self._evaluate_with_llm(client, judge_input)
            except Exception as e:
                logger.warning(
                    f"LLM Completeness Judge failed ({e}). Falling back to local deterministic evaluator."
                )

        return self._evaluate_deterministic(judge_input)

    def _evaluate_with_llm(
        self, client: BaseLLMClient, judge_input: CompletenessJudgeInput
    ) -> CompletenessJudgeOutput:
        """Executes LLM-as-a-judge completeness evaluation with strict JSON schema parsing."""
        evidence_blocks = []
        if judge_input.reference_answer:
            evidence_blocks.append(f"[REFERENCE ANSWER (EXPECTED COVERAGE)]:\n{judge_input.reference_answer}")
        if judge_input.source_document:
            evidence_blocks.append(f"[SOURCE DOCUMENT]:\n{judge_input.source_document}")
        if judge_input.retrieved_evidence:
            rag_text = "\n\n".join(
                [
                    f"Chunk ID ({e.chunk_id}) [{e.dataset_name}]:\n{clean_reference_passage(e.text)}"
                    for e in judge_input.retrieved_evidence
                ]
            )
            evidence_blocks.append(f"[RETRIEVED KNOWLEDGE BASE EVIDENCE]:\n{rag_text}")

        evidence_section = (
            "\n\n".join(evidence_blocks)
            if evidence_blocks
            else "NO REFERENCE ANSWER OR SOURCE PASSAGES PROVIDED — EVALUATE COMPLETENESS AGAINST PROMPT REQUIREMENTS."
        )

        user_prompt = f"""EVALUATE COMPLETENESS FOR THIS SUBMISSION:

[QUESTION / PROMPT]:
{judge_input.question}

[CANDIDATE AI-GENERATED RESPONSE]:
{judge_input.ai_response}

--- AVAILABLE REFERENCE CONTEXT ---
{evidence_section}
"""
        result_dict = client.generate_json(SYSTEM_PROMPT, user_prompt, temperature=0.0)

        raw_score = float(result_dict.get("score", 5.0))
        clamped_score = max(0.0, min(10.0, raw_score))
        classification = _classify_completeness_score(clamped_score)

        expected = list(result_dict.get("expected_aspects", []))
        addressed = list(result_dict.get("addressed_aspects", []))
        partial = list(result_dict.get("partially_addressed_aspects", []))
        missing = list(result_dict.get("missing_aspects", []))

        raw_cov = result_dict.get("aspect_coverage", [])
        aspect_coverage: List[AspectCoverageItem] = []
        for item in raw_cov:
            if isinstance(item, dict) and item.get("aspect"):
                st = str(item.get("status", "missing")).lower()
                if st not in ("addressed", "partially_addressed", "missing"):
                    st = "missing"
                aspect_coverage.append(
                    AspectCoverageItem(
                        aspect=str(item["aspect"]),
                        status=AspectCoverageStatus(st),
                        source=str(item.get("source", "question")),
                        detail=str(item.get("detail", "Evaluated by LLM judge.")),
                    )
                )

        total_asp = max(len(expected), len(addressed) + len(partial) + len(missing), 1)
        cov_ratio = min(1.0, (len(addressed) + 0.5 * len(partial)) / total_asp)

        return CompletenessJudgeOutput(
            agent="completeness_judge",
            score=clamped_score,
            classification=classification,
            reasoning=result_dict.get("reasoning", "Evaluated response completeness via LLM judge."),
            expected_aspects=expected,
            addressed_aspects=addressed,
            partially_addressed_aspects=partial,
            missing_aspects=missing,
            aspect_coverage=aspect_coverage,
            coverage_ratio=cov_ratio,
            confidence=ConfidenceLevel(str(result_dict.get("confidence", "high")).lower()),
            evaluator_model=getattr(client, "model", "llm-judge"),
        )

    def _evaluate_deterministic(
        self, judge_input: CompletenessJudgeInput
    ) -> CompletenessJudgeOutput:
        """
        Deterministic completeness evaluator that decomposes the prompt into sub-questions /
        constraints and cross-references expected reference points (from reference_answer,
        source_document, or RAG evidence) against the candidate AI response.
        """
        question = judge_input.question.strip()
        response = judge_input.ai_response.strip()
        embedder = get_embedding_service()

        # Check non-responsive or refusal answers immediately
        refusal_patterns = [
            r"\bi (don't|do not) know\b",
            r"\bi cannot (answer|help|provide)\b",
            r"\bno information provided\b",
            r"\bunable to answer\b",
        ]
        is_refusal = any(re.search(pat, response.lower()) for pat in refusal_patterns) and len(response.split()) < 25

        question_reqs = _extract_question_requirements(question)
        ref_expectations = _extract_reference_expectations(judge_input, question_reqs, embedder)

        resp_sents = split_sentences(response, min_len=4)
        resp_sent_embs = [embedder.embed_text(s) for s in resp_sents]
        full_resp_emb = embedder.embed_text(response)
        resp_tokens = extract_content_tokens(response)

        if is_refusal:
            cov_items = [
                AspectCoverageItem(
                    aspect=req,
                    status=AspectCoverageStatus.MISSING,
                    source="question",
                    detail="Response declines or states inability to answer this requirement.",
                )
                for req in question_reqs
            ]
            return CompletenessJudgeOutput(
                agent="completeness_judge",
                score=0.5,
                classification=CompletenessClassification.INCOMPLETE,
                reasoning="The response declines or states inability to answer the prompt, leaving all requested aspects unaddressed.",
                expected_aspects=question_reqs,
                addressed_aspects=[],
                partially_addressed_aspects=[],
                missing_aspects=question_reqs,
                aspect_coverage=cov_items,
                coverage_ratio=0.0,
                confidence=ConfidenceLevel.HIGH,
                evaluator_model="deterministic-completeness-v1",
            )

        # Evaluate each question sub-requirement
        addressed: List[str] = []
        partial: List[str] = []
        missing: List[str] = []
        aspect_coverage: List[AspectCoverageItem] = []

        # Helper to compute max sentence alignment, best matching response sentence, and token coverage
        def _measure_aspect_match(aspect_text: str) -> Tuple[float, str, float, int]:
            asp_emb = embedder.embed_text(aspect_text)
            best_sim = cosine_similarity(asp_emb, full_resp_emb)
            best_resp_sent = response
            if resp_sent_embs:
                sent_best_sim = -1.0
                for idx_s, s_emb in enumerate(resp_sent_embs):
                    sim = cosine_similarity(asp_emb, s_emb)
                    if sim > sent_best_sim:
                        sent_best_sim = sim
                        best_resp_sent = resp_sents[idx_s]
                if sent_best_sim > best_sim:
                    best_sim = sent_best_sim

            asp_tokens = extract_content_tokens(aspect_text)
            shared = asp_tokens.intersection(resp_tokens)
            tok_cov = len(shared) / max(len(asp_tokens), 1)
            return best_sim, best_resp_sent, tok_cov, len(shared)

        q_scores: List[float] = []
        for req in question_reqs:
            sim, _, tok_cov, shared_cnt = _measure_aspect_match(req)
            req_tokens = extract_content_tokens(req)

            # Check domain-specific interrogatives that expect concrete entities/mechanisms
            req_lower = req.lower()
            asks_where = bool(re.search(r"\bwhere\b", req_lower))
            asks_when = bool(re.search(r"\b(?:when|what year|which year)\b", req_lower))
            asks_why_how = bool(re.search(r"\b(?:why|how|causes?|explain)\b", req_lower))
            asks_examples = bool(re.search(r"\b(?:examples?|two|three|list|steps)\b", req_lower))

            # Penalize if 'where' was asked without location indicators or response is ultra-short fragment
            location_cues = bool(
                re.search(
                    r"\b(?:in|at|near|around|across|polar|arctic|antarctic|regions?|countries|poles|latitude|northern|southern|europe|asia|america|africa|earth)\b",
                    response.lower(),
                )
            )
            year_cues = bool(re.search(r"\b\d{3,4}\b", response))

            # Detect multi-part sub-clauses where one part is covered only superficially
            word_count = len(response.split())
            fragment_penalty = 0.0
            if word_count < 4:
                fragment_penalty = 0.25

            # Determine aspect coverage status
            # High similarity AND sufficient lexical alignment (or single concise fact question with solid semantic match)
            effective_sim = sim - fragment_penalty
            is_single_simple_q = len(question_reqs) == 1 and len(req_tokens) <= 4

            if len(question_reqs) > 1 and asks_where and not location_cues and shared_cnt == 0:
                status = AspectCoverageStatus.MISSING
                q_scores.append(0.0)
                detail = f"Prompt asks '{req}', but the response omits location or spatial context."
            elif (
                (effective_sim >= 0.56 and (tok_cov >= 0.34 or shared_cnt >= 1 or is_single_simple_q))
                or (effective_sim >= 0.66)
                or (tok_cov >= 0.55 and effective_sim >= 0.42)
            ):
                # Check if 'why/how' or 'examples' got only a trivial 1-line stub without elaboration
                if (asks_why_how or asks_examples) and word_count < 8 and len(ref_expectations) > 1:
                    status = AspectCoverageStatus.PARTIALLY_ADDRESSED
                    q_scores.append(0.55)
                    detail = f"Mentioned '{req}', but lacks the expected depth or supporting details."
                else:
                    status = AspectCoverageStatus.ADDRESSED
                    q_scores.append(1.0)
                    detail = f"Directly addressed in candidate response (semantic alignment: {sim:.2f})."
            elif effective_sim >= 0.36 or (tok_cov >= 0.25 and effective_sim >= 0.28):
                status = AspectCoverageStatus.PARTIALLY_ADDRESSED
                q_scores.append(0.5)
                detail = f"Partially touched on '{req}', but key details or direct answers are incomplete (alignment: {sim:.2f})."
            else:
                status = AspectCoverageStatus.MISSING
                q_scores.append(0.0)
                detail = f"Omitted from candidate response; no sufficient coverage detected (alignment: {sim:.2f})."

            if status == AspectCoverageStatus.ADDRESSED:
                addressed.append(req)
            elif status == AspectCoverageStatus.PARTIALLY_ADDRESSED:
                partial.append(req)
            else:
                missing.append(req)

            aspect_coverage.append(
                AspectCoverageItem(
                    aspect=req,
                    status=status,
                    source="question",
                    detail=detail,
                )
            )

        # Evaluate supplementary expected facts from reference_answer / source / RAG
        ref_scores: List[float] = []
        q_all_tokens = extract_content_tokens(question)
        q_nums = extract_years_and_numbers(question)
        resp_nums = extract_years_and_numbers(response)
        resp_entities = extract_proper_entities(response, exclude_tokens=q_all_tokens)

        # Filter out reference expectations that are purely single-sentence paraphrases
        # already satisfied by the single question requirement
        multi_fact_ref = len(ref_expectations) > 1
        for ref_text, ref_source in ref_expectations:
            sim, best_resp_sent, tok_cov, shared_cnt = _measure_aspect_match(ref_text)
            ref_assert_tokens = extract_content_tokens(ref_text) - q_all_tokens
            resp_assert_tokens = resp_tokens - q_all_tokens
            fact_overlap = len(ref_assert_tokens.intersection(resp_assert_tokens))
            fact_cov = fact_overlap / max(len(ref_assert_tokens), 1)

            # Check focal entities, years/numbers, and negation polarity
            ref_entities = extract_proper_entities(ref_text, exclude_tokens=q_all_tokens)
            entity_overlap = len(ref_entities.intersection(resp_entities))
            ref_nums = extract_years_and_numbers(ref_text) - q_nums
            num_mismatch = bool(ref_nums and not ref_nums.intersection(resp_nums))

            ref_neg = has_negation_polarity(ref_text)
            resp_neg = has_negation_polarity(best_resp_sent)
            polarity_mismatch = (
                ref_neg != resp_neg
                and (sim >= 0.45 or shared_cnt >= 2 or fact_overlap >= 1)
            )

            # For single-sentence references where the single question req already matched,
            # skip redundant paraphrase ONLY when polarity/entity/numbers actually agree!
            if (
                not multi_fact_ref
                and q_scores
                and q_scores[0] == 1.0
                and not polarity_mismatch
                and not num_mismatch
                and (not ref_entities or entity_overlap >= 1)
                and (sim >= 0.48 and fact_overlap >= 1)
            ):
                continue

            # Add concise summary label for reference point
            ref_label = ref_text if len(ref_text) <= 110 else ref_text[:107].rstrip() + "..."

            if polarity_mismatch:
                status = AspectCoverageStatus.MISSING
                ref_scores.append(0.0)
                detail = (
                    f"Response asserts opposite polarity relative to expected reference detail "
                    f"(similarity: {sim:.2f}, polarity conflict)."
                )
            elif num_mismatch and entity_overlap == 0 and fact_overlap == 0:
                status = AspectCoverageStatus.MISSING
                ref_scores.append(0.0)
                detail = (
                    f"Expected key dates/numbers ({', '.join(sorted(ref_nums))}) and focal facts "
                    f"from {ref_source.replace('_', ' ')} are absent from the response."
                )
            elif len(ref_entities) >= 1 and entity_overlap == 0 and fact_overlap <= 1:
                status = AspectCoverageStatus.MISSING
                ref_scores.append(0.0)
                detail = (
                    f"Expected focal subject/entity from {ref_source.replace('_', ' ')} "
                    f"is missing from the response despite topical similarity ({sim:.2f})."
                )
            elif num_mismatch:
                status = AspectCoverageStatus.PARTIALLY_ADDRESSED if fact_overlap >= 1 else AspectCoverageStatus.MISSING
                ref_scores.append(0.4 if fact_overlap >= 1 else 0.0)
                detail = (
                    f"Touches related concepts, but omits expected number/year "
                    f"({', '.join(sorted(ref_nums))})."
                )
            elif (
                (sim >= 0.62 and (fact_overlap >= 1 or len(ref_assert_tokens) == 0) and (not ref_entities or entity_overlap >= 1))
                or (fact_cov >= 0.45 and sim >= 0.42 and (not ref_entities or entity_overlap >= 1))
                or (fact_overlap >= 2 and sim >= 0.40)
            ):
                status = AspectCoverageStatus.ADDRESSED
                ref_scores.append(1.0)
                detail = f"Expected reference detail is covered (similarity: {sim:.2f})."
            elif (sim >= 0.45 and fact_overlap >= 1) or (fact_cov >= 0.25 and sim >= 0.38):
                status = AspectCoverageStatus.PARTIALLY_ADDRESSED
                ref_scores.append(0.5)
                detail = f"Reference detail only partially covered in response (similarity: {sim:.2f})."
            else:
                status = AspectCoverageStatus.MISSING
                ref_scores.append(0.0)
                detail = f"Expected information from {ref_source.replace('_', ' ')} is omitted from the response."

            # Avoid duplicating near-identical aspect names
            if ref_label.lower() not in {a.lower() for a in (addressed + partial + missing)}:
                if status == AspectCoverageStatus.ADDRESSED:
                    addressed.append(ref_label)
                elif status == AspectCoverageStatus.PARTIALLY_ADDRESSED:
                    partial.append(ref_label)
                else:
                    missing.append(ref_label)

                aspect_coverage.append(
                    AspectCoverageItem(
                        aspect=ref_label,
                        status=status,
                        source=ref_source,
                        detail=detail,
                    )
                )

        # Combine question requirement coverage and reference expectation coverage
        q_avg = sum(q_scores) / max(len(q_scores), 1)
        if ref_scores:
            r_avg = sum(ref_scores) / len(ref_scores)
            # 50% prompt requirement coverage, 50% expected reference information coverage
            weighted_cov = 0.50 * q_avg + 0.50 * r_avg
            # If zero expected reference points were covered at all, cap overall completeness
            if r_avg == 0.0:
                weighted_cov = min(weighted_cov, 0.35)
        else:
            weighted_cov = q_avg

        # Scale weighted coverage (0..1) into 0..10 score cleanly
        if weighted_cov >= 0.95:
            score = 9.5 + (weighted_cov - 0.95) * 10.0
        elif weighted_cov >= 0.75:
            score = 7.2 + ((weighted_cov - 0.75) / 0.20) * 2.1
        elif weighted_cov >= 0.40:
            score = 4.2 + ((weighted_cov - 0.40) / 0.35) * 2.6
        elif weighted_cov > 0.0:
            score = 1.5 + (weighted_cov / 0.40) * 2.3
        else:
            score = 0.5

        score = round(max(0.0, min(10.0, score)), 2)
        classification = _classify_completeness_score(score)
        expected_aspects = addressed + partial + missing
        total_cnt = max(len(expected_aspects), 1)
        coverage_ratio = round(min(1.0, (len(addressed) + 0.5 * len(partial)) / total_cnt), 4)

        # Build clear explanatory reasoning
        if classification == CompletenessClassification.FULLY_COMPLETE:
            reasoning = (
                f"The response is fully complete, addressing all {len(addressed)} identified prompt "
                "and reference requirements without notable omissions."
            )
        elif classification == CompletenessClassification.MOSTLY_COMPLETE:
            omitted_note = f" Minor omissions/partial details: {'; '.join((missing + partial)[:2])}." if (missing or partial) else ""
            reasoning = (
                f"The response covers most key requirements ({len(addressed)}/{total_cnt} fully addressed).{omitted_note}"
            )
        elif classification == CompletenessClassification.PARTIALLY_COMPLETE:
            omitted_list = missing or partial
            reasoning = (
                f"The response is partially complete ({len(addressed)} addressed, {len(partial)} partial, {len(missing)} omitted). "
                f"Missing or under-explained aspects: {'; '.join(omitted_list[:3])}."
            )
        else:
            omitted_list = missing or partial or expected_aspects
            reasoning = (
                f"The response is substantially incomplete ({len(missing)} of {total_cnt} expected aspects omitted). "
                f"Unaddressed requirements: {'; '.join(omitted_list[:3])}."
            )

        confidence = ConfidenceLevel.HIGH if (len(ref_expectations) > 0 or len(question_reqs) > 1 or score >= 8.5 or score <= 2.5) else ConfidenceLevel.MEDIUM

        return CompletenessJudgeOutput(
            agent="completeness_judge",
            score=score,
            classification=classification,
            reasoning=reasoning,
            expected_aspects=expected_aspects,
            addressed_aspects=addressed,
            partially_addressed_aspects=partial,
            missing_aspects=missing,
            aspect_coverage=aspect_coverage,
            coverage_ratio=coverage_ratio,
            confidence=confidence,
            evaluator_model="deterministic-completeness-v1",
        )
