"""
verdict_agent.py — Verdict Agent & Weighted Scoring Engine for Verity (Milestone 3.2).
Aggregates outputs from Relevance, Accuracy, Hallucination Detection, and Completeness
Judge Agents into a weighted overall score, normalized breakdown, critical-failure
safeguards, consolidated reasoning summary, and Pass / Needs Improvement / Fail verdict.
"""

import logging
from typing import Dict, List, Optional

from app.schemas.judge import (
    AccuracyClassification,
    CompletenessClassification,
    ConfidenceLevel,
    DimensionScoreBreakdown,
    HallucinationSeverity,
    RelevanceClassification,
    VerdictAgentInput,
    VerdictLabel,
    VerdictOutput,
)

logger = logging.getLogger(__name__)

# Documented weighted scoring model (docs/architecture/agent-design.md):
# S = 0.25*R + 0.35*A + 0.25*(10 - H) + 0.15*C
DEFAULT_WEIGHTS: Dict[str, float] = {
    "relevance": 0.25,
    "accuracy": 0.35,
    "hallucination": 0.25,
    "completeness": 0.15,
}

DIMENSION_LABELS: Dict[str, str] = {
    "relevance": "Relevance",
    "accuracy": "Accuracy",
    "hallucination": "Faithfulness (10 - Hallucination Risk)",
    "completeness": "Completeness",
}


class VerdictAgent:
    """
    Verdict Agent (Milestone 3.2).
    Combines multi-agent evaluation dimensions using a calibrated weighted scoring model
    with critical-failure safeguards to produce Pass, Needs Improvement, or Fail verdicts.
    """

    def __init__(self, weights: Optional[Dict[str, float]] = None):
        self.default_weights = dict(weights or DEFAULT_WEIGHTS)

    def _resolve_weights(
        self,
        custom_weights: Optional[Dict[str, float]],
        availability: Dict[str, bool],
    ) -> Dict[str, float]:
        """Normalizes weights across available dimensions so active weights sum to 1.0."""
        base = dict(self.default_weights)
        if custom_weights:
            for k, v in custom_weights.items():
                if k in base and v >= 0.0:
                    base[k] = float(v)

        active_sum = sum(w for dim, w in base.items() if availability.get(dim, False))
        if active_sum <= 0.0:
            return {dim: 0.0 for dim in base}

        return {
            dim: round((base[dim] / active_sum) if availability.get(dim, False) else 0.0, 4)
            for dim in ("relevance", "accuracy", "hallucination", "completeness")
        }

    def evaluate(self, verdict_input: VerdictAgentInput) -> VerdictOutput:
        """
        Aggregates specialist judge outputs into a final weighted score and verdict.
        """
        rel = verdict_input.relevance
        acc = verdict_input.accuracy
        hal = verdict_input.hallucination
        comp = verdict_input.completeness

        availability = {
            "relevance": rel is not None,
            "accuracy": acc is not None,
            "hallucination": hal is not None,
            "completeness": comp is not None,
        }

        weights = self._resolve_weights(verdict_input.weights, availability)

        breakdown: List[DimensionScoreBreakdown] = []
        weighted_sum = 0.0

        # 1. Relevance (0-10 higher is better)
        if rel is not None:
            r_norm = max(0.0, min(10.0, float(rel.score)))
            r_contrib = round(r_norm * weights["relevance"], 4)
            weighted_sum += r_contrib
            breakdown.append(
                DimensionScoreBreakdown(
                    dimension="relevance",
                    label=DIMENSION_LABELS["relevance"],
                    raw_score=round(rel.score, 2),
                    normalized_score=round(r_norm, 2),
                    weight=weights["relevance"],
                    weighted_contribution=round(r_contrib, 2),
                    status_label=rel.classification.value,
                    available=True,
                )
            )
        else:
            breakdown.append(
                DimensionScoreBreakdown(
                    dimension="relevance",
                    label=DIMENSION_LABELS["relevance"],
                    weight=0.0,
                    available=False,
                )
            )

        # 2. Accuracy (0-10 higher is better)
        if acc is not None:
            a_norm = max(0.0, min(10.0, float(acc.score)))
            a_contrib = round(a_norm * weights["accuracy"], 4)
            weighted_sum += a_contrib
            breakdown.append(
                DimensionScoreBreakdown(
                    dimension="accuracy",
                    label=DIMENSION_LABELS["accuracy"],
                    raw_score=round(acc.score, 2),
                    normalized_score=round(a_norm, 2),
                    weight=weights["accuracy"],
                    weighted_contribution=round(a_contrib, 2),
                    status_label=acc.classification.value,
                    available=True,
                )
            )
        else:
            breakdown.append(
                DimensionScoreBreakdown(
                    dimension="accuracy",
                    label=DIMENSION_LABELS["accuracy"],
                    weight=0.0,
                    available=False,
                )
            )

        # 3. Hallucination -> Faithfulness (0-10 normalized = 10 - risk)
        if hal is not None:
            h_norm = max(0.0, min(10.0, 10.0 - float(hal.score)))
            h_contrib = round(h_norm * weights["hallucination"], 4)
            weighted_sum += h_contrib
            breakdown.append(
                DimensionScoreBreakdown(
                    dimension="hallucination",
                    label=DIMENSION_LABELS["hallucination"],
                    raw_score=round(hal.score, 2),
                    normalized_score=round(h_norm, 2),
                    weight=weights["hallucination"],
                    weighted_contribution=round(h_contrib, 2),
                    status_label=hal.severity.value,
                    available=True,
                )
            )
        else:
            breakdown.append(
                DimensionScoreBreakdown(
                    dimension="hallucination",
                    label=DIMENSION_LABELS["hallucination"],
                    weight=0.0,
                    available=False,
                )
            )

        # 4. Completeness (0-10 higher is better)
        if comp is not None:
            c_norm = max(0.0, min(10.0, float(comp.score)))
            c_contrib = round(c_norm * weights["completeness"], 4)
            weighted_sum += c_contrib
            breakdown.append(
                DimensionScoreBreakdown(
                    dimension="completeness",
                    label=DIMENSION_LABELS["completeness"],
                    raw_score=round(comp.score, 2),
                    normalized_score=round(c_norm, 2),
                    weight=weights["completeness"],
                    weighted_contribution=round(c_contrib, 2),
                    status_label=comp.classification.value,
                    available=True,
                )
            )
        else:
            breakdown.append(
                DimensionScoreBreakdown(
                    dimension="completeness",
                    label=DIMENSION_LABELS["completeness"],
                    weight=0.0,
                    available=False,
                )
            )

        overall_score = round(max(0.0, min(10.0, weighted_sum)), 2)

        # ------------------------------------------------------------------
        # Critical Failure Safeguards & Diagnostic Extraction
        # ------------------------------------------------------------------
        strengths: List[str] = []
        weaknesses: List[str] = []
        major_issues: List[str] = []
        critical_failures: List[str] = []

        has_contradiction = False
        has_severe_hallucination = False

        if rel is not None:
            if rel.score >= 8.0:
                strengths.append(f"Strong prompt alignment (Relevance: {rel.score:.1f}/10.0).")
            elif rel.score >= 6.0:
                weaknesses.append(f"Moderate topical drift or tangential details (Relevance: {rel.score:.1f}/10.0).")
            elif rel.classification in (RelevanceClassification.UNRELATED, RelevanceClassification.OFF_TOPIC) and rel.score < 3.5:
                msg = f"Off-topic or unrelated response fails to address the question (Relevance: {rel.score:.1f}/10.0)."
                critical_failures.append(msg)
                major_issues.append(msg)
            else:
                msg = f"Weak relevance to the submitted prompt (Relevance: {rel.score:.1f}/10.0)."
                weaknesses.append(msg)
                major_issues.append(msg)

        if acc is not None:
            if acc.classification == AccuracyClassification.CONTRADICTORY:
                has_contradiction = True
                msg = f"Direct factual contradiction against reference truth (Accuracy: {acc.score:.1f}/10.0)."
                critical_failures.append(msg)
                major_issues.append(msg)
            elif acc.classification == AccuracyClassification.LARGELY_INACCURATE or acc.score < 4.0:
                msg = f"Largely inaccurate factual content (Accuracy: {acc.score:.1f}/10.0)."
                critical_failures.append(msg)
                major_issues.append(msg)
            elif acc.score >= 8.0:
                strengths.append(f"High factual accuracy backed by reference evidence (Accuracy: {acc.score:.1f}/10.0).")
            else:
                weaknesses.append(
                    f"Partial factual verification or mixed support (Accuracy: {acc.score:.1f}/10.0)."
                )
                if acc.contradictory_claims:
                    major_issues.append(
                        f"Accuracy Judge flagged {len(acc.contradictory_claims)} disputed or unverified claim(s)."
                    )

        if hal is not None:
            if hal.contradicted_claims_count > 0 or hal.severity == HallucinationSeverity.SEVERE:
                has_severe_hallucination = True
                msg = (
                    f"Severe hallucination risk ({hal.score:.1f}/10.0): "
                    f"{hal.contradicted_claims_count} contradicted and {hal.unsupported_claims_count} unsupported claim(s)."
                )
                critical_failures.append(msg)
                major_issues.append(msg)
            elif hal.severity == HallucinationSeverity.HIGH or hal.score >= 6.6:
                msg = (
                    f"High hallucination risk ({hal.score:.1f}/10.0): "
                    f"{hal.unsupported_claims_count} ungrounded claim(s) lack reference backing."
                )
                critical_failures.append(msg)
                major_issues.append(msg)
            elif hal.severity == HallucinationSeverity.MODERATE or hal.hallucination_detected:
                msg = (
                    f"Moderate hallucination risk ({hal.score:.1f}/10.0): "
                    f"{hal.unsupported_claims_count} unsupported statement(s) detected."
                )
                weaknesses.append(msg)
                major_issues.append(msg)
            else:
                strengths.append(
                    f"Grounded in available evidence with no hallucinations detected (Risk: {hal.score:.1f}/10.0)."
                )

        if comp is not None:
            if comp.score >= 8.5:
                strengths.append(
                    f"Comprehensive coverage of prompt requirements (Completeness: {comp.score:.1f}/10.0)."
                )
            elif comp.score >= 6.0:
                if comp.missing_aspects or comp.partially_addressed_aspects:
                    omitted_preview = ", ".join((comp.missing_aspects + comp.partially_addressed_aspects)[:2])
                    weaknesses.append(
                        f"Minor completeness gaps (Completeness: {comp.score:.1f}/10.0) — partial/omitted: {omitted_preview}."
                    )
                else:
                    weaknesses.append(f"Minor elaboration gaps (Completeness: {comp.score:.1f}/10.0).")
            else:
                omitted_preview = ", ".join(comp.missing_aspects[:2]) if comp.missing_aspects else "core requirements"
                msg = f"Substantial omissions detected (Completeness: {comp.score:.1f}/10.0) — missing: {omitted_preview}."
                weaknesses.append(msg)
                major_issues.append(msg)

        # Apply critical-failure score caps so overall score never misleads users
        raw_weighted_score = overall_score
        score_capped = False
        cap_reason: Optional[str] = None
        if has_contradiction or has_severe_hallucination:
            capped = round(min(overall_score, 1.5), 2)
            if capped < overall_score:
                score_capped = True
                cap_reason = "Capped at 1.50 due to Critical Factual Contradiction / Severe Hallucination Safeguard."
            overall_score = capped
        elif critical_failures:
            capped = round(min(overall_score, 3.9), 2)
            if capped < overall_score:
                score_capped = True
                cap_reason = "Capped at 3.90 due to Critical Evaluation Failure Safeguard."
            overall_score = capped

        # ------------------------------------------------------------------
        # Final Verdict Classification: Pass | Needs Improvement | Fail
        # ------------------------------------------------------------------
        dimension_floor_breach = any(
            [
                rel is not None and rel.score < 6.5,
                acc is not None and acc.score < 6.5,
                comp is not None and comp.score < 6.0,
                hal is not None and hal.score > 3.5,
            ]
        )

        if critical_failures or overall_score < 4.5:
            verdict = VerdictLabel.FAIL
        elif overall_score >= 7.5 and not dimension_floor_breach:
            verdict = VerdictLabel.PASS
        else:
            verdict = VerdictLabel.NEEDS_IMPROVEMENT

        # ------------------------------------------------------------------
        # Consolidated Reasoning Summary
        # ------------------------------------------------------------------
        active_count = sum(1 for v in availability.values() if v)
        if active_count < 4:
            weaknesses.append(f"Partial pipeline execution: {4 - active_count} evaluation agent(s) did not return scores.")

        if verdict == VerdictLabel.PASS:
            summary_lead = (
                f"Verdict: PASS (Weighted Score: {overall_score:.2f}/10.0). "
                "The response meets quality benchmarks across relevance, factual accuracy, grounding, and completeness."
            )
        elif verdict == VerdictLabel.NEEDS_IMPROVEMENT:
            issue_hint = major_issues[0] if major_issues else (weaknesses[0] if weaknesses else "Some evaluation dimensions require stronger support or fuller coverage.")
            summary_lead = (
                f"Verdict: NEEDS IMPROVEMENT (Weighted Score: {overall_score:.2f}/10.0). "
                f"The response shows acceptable baseline utility but exhibits notable gaps: {issue_hint}"
            )
        else:
            failure_hint = critical_failures[0] if critical_failures else (major_issues[0] if major_issues else "Overall weighted performance fell below the passing threshold.")
            summary_lead = (
                f"Verdict: FAIL (Weighted Score: {overall_score:.2f}/10.0). "
                f"Critical quality issues prevent acceptance: {failure_hint}"
            )

        if strengths and verdict != VerdictLabel.PASS:
            summary_tail = f" Observed strengths: {strengths[0]}"
        elif weaknesses and verdict == VerdictLabel.PASS:
            summary_tail = f" Minor note: {weaknesses[0]}"
        else:
            summary_tail = ""

        reasoning_summary = f"{summary_lead}{summary_tail}".strip()

        # Determine aggregate confidence
        agent_confidences = [
            j.confidence for j in (rel, acc, hal, comp) if j is not None
        ]
        if active_count == 0 or any(c == ConfidenceLevel.LOW for c in agent_confidences):
            confidence = ConfidenceLevel.MEDIUM if critical_failures else ConfidenceLevel.LOW
        elif all(c == ConfidenceLevel.HIGH for c in agent_confidences) or critical_failures:
            confidence = ConfidenceLevel.HIGH
        else:
            confidence = ConfidenceLevel.MEDIUM

        return VerdictOutput(
            agent="verdict_agent",
            verdict=verdict,
            overall_score=overall_score,
            raw_weighted_score=raw_weighted_score,
            score_capped=score_capped,
            cap_reason=cap_reason,
            weights=weights,
            dimension_breakdown=breakdown,
            strengths=strengths,
            weaknesses=weaknesses,
            major_issues=major_issues,
            critical_failures=critical_failures,
            reasoning_summary=reasoning_summary,
            confidence=confidence,
            evaluator_model="weighted-verdict-v1",
        )
