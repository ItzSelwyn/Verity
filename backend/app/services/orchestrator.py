"""
orchestrator.py — Evaluation Orchestrator Service for Verity.
Coordinates data flow from user submissions through the Reference Knowledge Base (RAG)
and dispatches to specialized Judge Agents.
"""

import logging
import os
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy.orm import Session

from app.core.config import ENABLE_ADVERSARIAL_CHECK, ENABLE_LIVE_WEB_FALLBACK
from app.schemas.judge import (
    RelevanceJudgeInput,
    RelevanceJudgeOutput,
    AccuracyJudgeInput,
    AccuracyJudgeOutput,
    AccuracyClassification,
    HallucinationJudgeInput,
    HallucinationJudgeOutput,
    HallucinationSeverity,
    CompletenessJudgeInput,
    CompletenessJudgeOutput,
    VerdictAgentInput,
    VerdictLabel,
    VerdictOutput,
    RetrievedEvidenceItem,
    DynamicEvidenceReport,
    OrchestratedEvaluationResult,
    EvaluationRunStatus,
)
from app.agents.relevance_judge import RelevanceJudgeAgent
from app.agents.accuracy_judge import AccuracyJudgeAgent
from app.agents.hallucination_judge import HallucinationDetectionAgent
from app.agents.completeness_judge import CompletenessJudgeAgent
from app.agents.verdict_agent import VerdictAgent
from app.services import audit_service
from app.services.evaluation_service import get_evaluation
from app.rag.dynamic_retrieval import DynamicEvidenceEngine
from app.rag.retriever import get_semantic_retriever

logger = logging.getLogger(__name__)


class EvaluationOrchestrator:
    """
    Central coordinator for the multi-agent evaluation workflow.
    Manages context preparation, RAG evidence retrieval, and judge agent execution.
    """

    def __init__(
        self,
        relevance_judge: Optional[RelevanceJudgeAgent] = None,
        accuracy_judge: Optional[AccuracyJudgeAgent] = None,
        hallucination_judge: Optional[HallucinationDetectionAgent] = None,
        completeness_judge: Optional[CompletenessJudgeAgent] = None,
        verdict_agent: Optional[VerdictAgent] = None,
    ):
        self.relevance_judge = relevance_judge or RelevanceJudgeAgent()
        self.accuracy_judge = accuracy_judge or AccuracyJudgeAgent()
        self.hallucination_judge = hallucination_judge or HallucinationDetectionAgent()
        self.completeness_judge = completeness_judge or CompletenessJudgeAgent()
        self.verdict_agent = verdict_agent or VerdictAgent()

    def evaluate_relevance(
        self,
        question: str,
        ai_response: str,
        context: Optional[str] = None,
    ) -> RelevanceJudgeOutput:
        """
        Directly evaluates relevance for an ad-hoc question and response pair.
        """
        judge_input = RelevanceJudgeInput(
            question=question,
            ai_response=ai_response,
            context=context,
        )
        return self.relevance_judge.evaluate(judge_input)

    def evaluate_accuracy(
        self,
        question: str,
        ai_response: str,
        reference_answer: Optional[str] = None,
        source_document: Optional[str] = None,
        retrieved_evidence: Optional[list] = None,
    ) -> AccuracyJudgeOutput:
        """
        Directly evaluates factual accuracy for an ad-hoc question and response pair
        against reference answers, source text, and RAG evidence.
        """
        judge_input = AccuracyJudgeInput(
            question=question,
            ai_response=ai_response,
            reference_answer=reference_answer,
            source_document=source_document,
            retrieved_evidence=retrieved_evidence or [],
        )
        return self.accuracy_judge.evaluate(judge_input)

    def evaluate_hallucination(
        self,
        question: str,
        ai_response: str,
        reference_answer: Optional[str] = None,
        source_document: Optional[str] = None,
        retrieved_evidence: Optional[list] = None,
    ) -> HallucinationJudgeOutput:
        """
        Directly evaluates fine-grained hallucination risk and claim-level grounding.
        """
        judge_input = HallucinationJudgeInput(
            question=question,
            ai_response=ai_response,
            reference_answer=reference_answer,
            source_document=source_document,
            retrieved_evidence=retrieved_evidence or [],
        )
        return self.hallucination_judge.evaluate(judge_input)

    def evaluate_completeness(
        self,
        question: str,
        ai_response: str,
        reference_answer: Optional[str] = None,
        source_document: Optional[str] = None,
        retrieved_evidence: Optional[list] = None,
    ) -> CompletenessJudgeOutput:
        """
        Directly evaluates response completeness against question sub-parts,
        reference answers, source text, and retrieved RAG evidence.
        """
        judge_input = CompletenessJudgeInput(
            question=question,
            ai_response=ai_response,
            reference_answer=reference_answer,
            source_document=source_document,
            retrieved_evidence=retrieved_evidence or [],
        )
        return self.completeness_judge.evaluate(judge_input)

    def evaluate_verdict(
        self,
        question: str,
        ai_response: str,
        relevance: Optional[RelevanceJudgeOutput] = None,
        accuracy: Optional[AccuracyJudgeOutput] = None,
        hallucination: Optional[HallucinationJudgeOutput] = None,
        completeness: Optional[CompletenessJudgeOutput] = None,
        weights: Optional[dict] = None,
    ) -> VerdictOutput:
        """
        Aggregates specialist judge outputs via the Verdict Agent weighted scoring model.
        """
        verdict_input = VerdictAgentInput(
            question=question,
            ai_response=ai_response,
            relevance=relevance,
            accuracy=accuracy,
            hallucination=hallucination,
            completeness=completeness,
            weights=weights,
        )
        return self.verdict_agent.evaluate(verdict_input)

    def evaluate_submission(
        self,
        db: Session,
        submission_id: int,
        enable_live_fallback: Optional[bool] = None,
        enable_adversarial_check: Optional[bool] = None,
    ) -> OrchestratedEvaluationResult:
        """
        Runs the evaluation pipeline for a stored evaluation submission.
        Fetches the submission from the database, runs the active judge agents,
        updates the database status, and returns the structured evaluation result.
        """
        submission = get_evaluation(db, submission_id)
        if not submission:
            raise ValueError(f"Submission with ID {submission_id} not found.")

        # Update status to running
        submission.status = "running"
        db.commit()
        db.refresh(submission)

        try:
            # 1. Prepare evaluation context: combine user source document with RAG retrieved evidence
            combined_context_parts = []
            if submission.source_document:
                combined_context_parts.append(f"User Source Document:\n{submission.source_document}")
            if submission.reference_answer:
                combined_context_parts.append(f"Reference Answer:\n{submission.reference_answer}")

            # Also run Dynamic Evidence & Freshness Engine (ChromaDB + Temporal Decay + Live Fallback + Adversarial Check)
            retrieved_items = []
            dynamic_report: Optional[DynamicEvidenceReport] = None
            try:
                retriever = get_semantic_retriever()
                has_user_ground_truth = bool(
                    (submission.reference_answer and submission.reference_answer.strip())
                    or (submission.source_document and submission.source_document.strip())
                )
                use_live = (
                    enable_live_fallback
                    if enable_live_fallback is not None
                    else (
                        ENABLE_LIVE_WEB_FALLBACK
                        and not has_user_ground_truth
                        and not bool(os.getenv("PYTEST_CURRENT_TEST"))
                    )
                )
                use_adv = (
                    enable_adversarial_check
                    if enable_adversarial_check is not None
                    else ENABLE_ADVERSARIAL_CHECK
                )

                dynamic_engine = DynamicEvidenceEngine(retriever=retriever)
                retrieval_pkg = dynamic_engine.retrieve(
                    query=submission.question,
                    ai_response=submission.ai_response,
                    top_k=3,
                    enable_live_fallback=use_live,
                    enable_adversarial_check=use_adv,
                )
                meta = retrieval_pkg.metadata
                dynamic_report = DynamicEvidenceReport(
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
                )
                if retrieval_pkg.passages:
                    for p in retrieval_pkg.passages:
                        retrieved_items.append(
                            RetrievedEvidenceItem(
                                chunk_id=p.chunk_id,
                                text=p.text,
                                similarity_score=p.similarity_score,
                                dataset_name=p.dataset_name,
                                source_record_id=p.source_record_id,
                                title=p.title,
                                category=p.category,
                                source_date=p.source_date,
                                freshness_status=p.freshness_status,
                                evidence_role=p.evidence_role,
                                source_url=p.source_url,
                            )
                        )
                    rag_evidence = "\n\n".join([p.text for p in retrieval_pkg.passages])
                    combined_context_parts.append(f"Retrieved Knowledge Base Evidence:\n{rag_evidence}")
            except Exception as rag_err:
                logger.warning(f"RAG retrieval skipped during orchestration: {rag_err}")

            full_context = "\n\n---\n\n".join(combined_context_parts) if combined_context_parts else None

            # 2. Run Relevance Judge Agent (M2.1)
            relevance_output = self.evaluate_relevance(
                question=submission.question,
                ai_response=submission.ai_response,
                context=full_context,
            )

            # 3. Run Accuracy Judge Agent (M2.2)
            accuracy_output = self.evaluate_accuracy(
                question=submission.question,
                ai_response=submission.ai_response,
                reference_answer=submission.reference_answer,
                source_document=submission.source_document,
                retrieved_evidence=retrieved_items,
            )

            # 4. Run Hallucination Detection Agent (M2.3)
            hallucination_output = self.evaluate_hallucination(
                question=submission.question,
                ai_response=submission.ai_response,
                reference_answer=submission.reference_answer,
                source_document=submission.source_document,
                retrieved_evidence=retrieved_items,
            )

            # 5. Run Completeness Judge Agent (M3.1)
            completeness_output = self.evaluate_completeness(
                question=submission.question,
                ai_response=submission.ai_response,
                reference_answer=submission.reference_answer,
                source_document=submission.source_document,
                retrieved_evidence=retrieved_items,
            )

            # 6. Run Verdict Agent (M3.2) for weighted scoring & final verdict
            verdict_output = self.evaluate_verdict(
                question=submission.question,
                ai_response=submission.ai_response,
                relevance=relevance_output,
                accuracy=accuracy_output,
                hallucination=hallucination_output,
                completeness=completeness_output,
            )

            composite_score = verdict_output.overall_score
            if (
                accuracy_output.classification == AccuracyClassification.CONTRADICTORY
                or hallucination_output.severity == HallucinationSeverity.SEVERE
            ):
                verdict = f"{verdict_output.verdict.value} — Critical Contradiction Detected: {accuracy_output.reasoning}"
            elif (
                hallucination_output.hallucination_detected
                and hallucination_output.severity in (HallucinationSeverity.HIGH, HallucinationSeverity.MODERATE)
            ):
                verdict = f"{verdict_output.verdict.value} — Hallucination Risk Detected: {hallucination_output.reasoning}"
            elif verdict_output.verdict == VerdictLabel.PASS:
                verdict = (
                    "Pass — Verified Reliable: Response is relevant, factually accurate, grounded, "
                    "and sufficiently complete."
                )
            else:
                verdict = f"{verdict_output.verdict.value} — {verdict_output.reasoning_summary}"

            privacy_audit = audit_service.get_audit_entry_for_submission(db, submission_id)

            result = OrchestratedEvaluationResult(
                submission_id=str(submission.id),
                status=EvaluationRunStatus.COMPLETED,
                relevance=relevance_output,
                accuracy=accuracy_output,
                hallucination=hallucination_output,
                completeness=completeness_output,
                retrieved_evidence=retrieved_items,
                dynamic_evidence=dynamic_report,
                verdict_details=verdict_output,
                overall_score=composite_score,
                verdict=verdict,
                privacy_audit=privacy_audit,
                created_at=datetime.now(timezone.utc).isoformat(),
            )

            # Update submission status and persist result JSON in database
            submission.status = "completed"
            submission.evaluation_result = result.model_dump_json()
            db.commit()

            return result

        except Exception as err:
            logger.error(f"Error during evaluation orchestration: {err}", exc_info=True)
            submission.status = "failed"
            db.commit()
            raise


# Singleton instance
_orchestrator: Optional[EvaluationOrchestrator] = None


def get_evaluation_orchestrator() -> EvaluationOrchestrator:
    """Provides a singleton instance of the EvaluationOrchestrator."""
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = EvaluationOrchestrator()
    return _orchestrator
