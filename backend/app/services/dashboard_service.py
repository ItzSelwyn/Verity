"""
dashboard_service.py — Aggregates stored single and batch evaluation records into
metrics, score distributions, batch trends, recurring issues, and drill-down rows.
"""

from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.batch import BatchEvaluationItem, BatchEvaluationRun
from app.models.evaluation import EvaluationSubmission
from app.schemas.dashboard import (
    BatchFilterOption,
    BatchTrendPoint,
    CompletenessDashboardStats,
    DashboardRecordItem,
    DashboardSummaryResponse,
    DimensionDistribution,
    HallucinationDashboardStats,
    MissingAspectStat,
    RecurringIssueItem,
    ScoreBucketItem,
)
from app.schemas.judge import OrchestratedEvaluationResult


SCORE_BANDS = (
    ("0.0–3.9 (Critical)", 0.0, 3.999),
    ("4.0–6.9 (Moderate)", 4.0, 6.999),
    ("7.0–8.9 (Strong)", 7.0, 8.999),
    ("9.0–10.0 (Excellent)", 9.0, 10.001),
)


@dataclass
class _EvaluatedEntry:
    submission_id: Optional[int]
    batch_id: Optional[int]
    batch_item_id: Optional[int]
    batch_filename: Optional[str]
    record_identifier: str
    source_type: str
    question: str
    created_at: datetime
    result: OrchestratedEvaluationResult
    relevance_score: Optional[float]
    accuracy_score: Optional[float]
    hallucination_score: Optional[float]
    completeness_score: Optional[float]
    overall_score: Optional[float]
    verdict_label: str
    hallucination_detected: bool


def _infer_verdict_label(res: OrchestratedEvaluationResult) -> str:
    if res.verdict_details and res.verdict_details.verdict:
        return res.verdict_details.verdict.value
    if res.verdict:
        if res.verdict.startswith("Pass"):
            return "Pass"
        if res.verdict.startswith("Needs Improvement"):
            return "Needs Improvement"
        if res.verdict.startswith("Fail") or "Contradiction" in res.verdict:
            return "Fail"
    score = res.overall_score
    if score is not None:
        if score >= 7.5:
            return "Pass"
        if score >= 4.5:
            return "Needs Improvement"
        return "Fail"
    return "Needs Improvement"


def _parse_result(raw_json: Optional[str]) -> Optional[OrchestratedEvaluationResult]:
    if not raw_json or not raw_json.strip():
        return None
    try:
        return OrchestratedEvaluationResult.model_validate_json(raw_json)
    except Exception:
        return None


def _compute_avg(vals: List[Optional[float]]) -> Optional[float]:
    nums = [v for v in vals if v is not None]
    if not nums:
        return None
    return round(sum(nums) / len(nums), 2)


def _build_distribution(dimension: str, label: str, scores: List[Optional[float]]) -> DimensionDistribution:
    valid = [s for s in scores if s is not None]
    total = len(valid)
    buckets: List[ScoreBucketItem] = []
    for band_name, lo, hi in SCORE_BANDS:
        cnt = sum(1 for s in valid if lo <= s < hi)
        pct = round((cnt / total) * 100.0, 1) if total > 0 else 0.0
        buckets.append(ScoreBucketItem(band=band_name, count=cnt, percentage=pct))
    return DimensionDistribution(
        dimension=dimension,
        label=label,
        average_score=_compute_avg(valid),
        buckets=buckets,
    )


def _load_all_evaluated_entries(db: Session) -> tuple[List[_EvaluatedEntry], List[BatchEvaluationRun]]:
    """
    Loads all completed evaluations across both BatchEvaluationItem and standalone
    EvaluationSubmission rows without double-counting batch-linked submissions.
    """
    batches = (
        db.query(BatchEvaluationRun)
        .order_by(BatchEvaluationRun.id.asc())
        .all()
    )
    batch_name_map = {b.id: b.filename for b in batches}

    batch_items = (
        db.query(BatchEvaluationItem)
        .filter(BatchEvaluationItem.status == "completed")
        .all()
    )

    entries: List[_EvaluatedEntry] = []
    batch_linked_submission_ids = set()

    for it in batch_items:
        if it.submission_id is not None:
            batch_linked_submission_ids.add(it.submission_id)
        parsed = _parse_result(it.evaluation_result_json)
        if not parsed:
            continue
        verdict_lbl = it.verdict_label or _infer_verdict_label(parsed)
        hal_det = (
            bool(it.hallucination_detected)
            if it.hallucination_detected is not None
            else (parsed.hallucination.hallucination_detected if parsed.hallucination else False)
        )
        entries.append(
            _EvaluatedEntry(
                submission_id=it.submission_id,
                batch_id=it.batch_id,
                batch_item_id=it.id,
                batch_filename=batch_name_map.get(it.batch_id),
                record_identifier=it.record_identifier,
                source_type="batch",
                question=it.question,
                created_at=it.created_at,
                result=parsed,
                relevance_score=it.relevance_score if it.relevance_score is not None else (parsed.relevance.score if parsed.relevance else None),
                accuracy_score=it.accuracy_score if it.accuracy_score is not None else (parsed.accuracy.score if parsed.accuracy else None),
                hallucination_score=it.hallucination_score if it.hallucination_score is not None else (parsed.hallucination.score if parsed.hallucination else None),
                completeness_score=it.completeness_score if it.completeness_score is not None else (parsed.completeness.score if parsed.completeness else None),
                overall_score=it.overall_score if it.overall_score is not None else parsed.overall_score,
                verdict_label=verdict_lbl,
                hallucination_detected=hal_det,
            )
        )

    standalone_subs = (
        db.query(EvaluationSubmission)
        .filter(EvaluationSubmission.status == "completed")
        .all()
    )
    for sub in standalone_subs:
        if sub.id in batch_linked_submission_ids:
            continue
        parsed = _parse_result(sub.evaluation_result)
        if not parsed:
            continue
        entries.append(
            _EvaluatedEntry(
                submission_id=sub.id,
                batch_id=None,
                batch_item_id=None,
                batch_filename=None,
                record_identifier=f"SUB-{sub.id}",
                source_type="single",
                question=sub.question,
                created_at=sub.created_at,
                result=parsed,
                relevance_score=parsed.relevance.score if parsed.relevance else None,
                accuracy_score=parsed.accuracy.score if parsed.accuracy else None,
                hallucination_score=parsed.hallucination.score if parsed.hallucination else None,
                completeness_score=parsed.completeness.score if parsed.completeness else None,
                overall_score=parsed.overall_score,
                verdict_label=_infer_verdict_label(parsed),
                hallucination_detected=parsed.hallucination.hallucination_detected if parsed.hallucination else False,
            )
        )

    return entries, batches


def get_dashboard_summary(
    db: Session,
    scope: str = "all",
    batch_id: Optional[int] = None,
    verdict: Optional[str] = None,
    min_score: Optional[float] = None,
    max_score: Optional[float] = None,
    hallucination_only: Optional[bool] = None,
) -> DashboardSummaryResponse:
    """
    Computes filtered and batch-trend analytics across stored evaluation records.
    """
    all_entries, batches = _load_all_evaluated_entries(db)

    # Apply dashboard filters
    filtered: List[_EvaluatedEntry] = []
    for entry in all_entries:
        if scope == "single" and entry.source_type != "single":
            continue
        if scope == "batch" and entry.source_type != "batch":
            continue
        if batch_id is not None and entry.batch_id != batch_id:
            continue
        if verdict and entry.verdict_label != verdict:
            continue
        if min_score is not None and (entry.overall_score is None or entry.overall_score < min_score):
            continue
        if max_score is not None and (entry.overall_score is None or entry.overall_score > max_score):
            continue
        if hallucination_only is True and not entry.hallucination_detected:
            continue
        filtered.append(entry)

    total = len(filtered)
    single_count = sum(1 for e in filtered if e.source_type == "single")
    batch_item_count = sum(1 for e in filtered if e.source_type == "batch")

    pass_cnt = sum(1 for e in filtered if e.verdict_label == "Pass")
    needs_cnt = sum(1 for e in filtered if e.verdict_label == "Needs Improvement")
    fail_cnt = sum(1 for e in filtered if e.verdict_label == "Fail")

    def _pct(n: int, denom: int) -> float:
        return round((n / denom) * 100.0, 1) if denom > 0 else 0.0

    rel_scores = [e.relevance_score for e in filtered]
    acc_scores = [e.accuracy_score for e in filtered]
    hal_scores = [e.hallucination_score for e in filtered]
    faith_scores = [
        round(max(0.0, 10.0 - s), 2) if s is not None else None for s in hal_scores
    ]
    comp_scores = [e.completeness_score for e in filtered]
    overall_scores = [e.overall_score for e in filtered]

    score_distributions = [
        _build_distribution("overall", "Weighted Overall Score", overall_scores),
        _build_distribution("relevance", "Relevance", rel_scores),
        _build_distribution("accuracy", "Accuracy", acc_scores),
        _build_distribution("faithfulness", "Faithfulness (10 - Hallucination Risk)", faith_scores),
        _build_distribution("completeness", "Completeness", comp_scores),
    ]

    # Hallucination & Claim statistics
    hal_responses = sum(1 for e in filtered if e.hallucination_detected)
    total_claims = 0
    supported_claims = 0
    unsupported_claims = 0
    contradicted_claims = 0
    sev_counter: Counter = Counter({"none": 0, "low": 0, "moderate": 0, "high": 0, "severe": 0})

    # Completeness omission statistics
    responses_with_omissions = 0
    total_aspects = 0
    addressed_aspects = 0
    partial_aspects = 0
    missing_aspects = 0
    missing_counter: Counter = Counter()

    # Recurring issue counters
    cnt_contradiction = 0
    cnt_unsupported = 0
    cnt_low_accuracy = 0
    cnt_low_relevance = 0
    cnt_incomplete = 0

    records: List[DashboardRecordItem] = []

    for e in sorted(filtered, key=lambda x: x.created_at, reverse=True):
        hal = e.result.hallucination
        comp = e.result.completeness

        u_cnt = 0
        c_cnt = 0
        if hal:
            total_claims += hal.total_claims
            supported_claims += hal.supported_claims_count
            unsupported_claims += hal.unsupported_claims_count
            contradicted_claims += hal.contradicted_claims_count
            u_cnt = hal.unsupported_claims_count
            c_cnt = hal.contradicted_claims_count
            sev_counter[hal.severity.value] += 1
            if c_cnt > 0:
                cnt_contradiction += 1
            if u_cnt > 0:
                cnt_unsupported += 1

        m_cnt = 0
        if comp:
            a_c = len(comp.addressed_aspects)
            p_c = len(comp.partially_addressed_aspects)
            m_c = len(comp.missing_aspects)
            m_cnt = m_c
            total_aspects += a_c + p_c + m_c
            addressed_aspects += a_c
            partial_aspects += p_c
            missing_aspects += m_c
            if m_c > 0 or p_c > 0:
                responses_with_omissions += 1
            if m_c > 0 or comp.score < 6.0:
                cnt_incomplete += 1
            for m_item in comp.missing_aspects:
                normalized = m_item.strip()
                if len(normalized) > 80:
                    normalized = normalized[:77].rstrip() + "..."
                missing_counter[normalized] += 1

        if e.accuracy_score is not None and e.accuracy_score < 5.0:
            cnt_low_accuracy += 1
        if e.relevance_score is not None and e.relevance_score < 6.0:
            cnt_low_relevance += 1

        records.append(
            DashboardRecordItem(
                submission_id=e.submission_id,
                batch_id=e.batch_id,
                batch_item_id=e.batch_item_id,
                batch_filename=e.batch_filename,
                record_identifier=e.record_identifier,
                source_type=e.source_type,
                question=e.question,
                relevance_score=e.relevance_score,
                accuracy_score=e.accuracy_score,
                hallucination_score=e.hallucination_score,
                completeness_score=e.completeness_score,
                overall_score=e.overall_score,
                verdict_label=e.verdict_label,
                hallucination_detected=e.hallucination_detected,
                unsupported_claims_count=u_cnt,
                contradicted_claims_count=c_cnt,
                missing_aspects_count=m_cnt,
                created_at=e.created_at,
            )
        )

    hallucination_stats = HallucinationDashboardStats(
        responses_with_hallucinations=hal_responses,
        hallucination_frequency_pct=_pct(hal_responses, total),
        total_claims_checked=total_claims,
        supported_claims=supported_claims,
        unsupported_claims=unsupported_claims,
        contradicted_claims=contradicted_claims,
        unsupported_claim_frequency_pct=_pct(unsupported_claims, total_claims),
        severity_breakdown=dict(sev_counter),
    )

    completeness_stats = CompletenessDashboardStats(
        responses_with_omissions=responses_with_omissions,
        omission_frequency_pct=_pct(responses_with_omissions, total),
        total_aspects_checked=total_aspects,
        addressed_aspects_count=addressed_aspects,
        partial_aspects_count=partial_aspects,
        missing_aspects_count=missing_aspects,
        top_missing_aspects=[
            MissingAspectStat(aspect=asp, count=cnt)
            for asp, cnt in missing_counter.most_common(6)
        ],
    )

    recurring_issues = sorted(
        [
            RecurringIssueItem(
                issue_key="incomplete_omissions",
                label="Missing or Incomplete Prompt Aspects",
                count=cnt_incomplete,
                percentage=_pct(cnt_incomplete, total),
            ),
            RecurringIssueItem(
                issue_key="unsupported_claims",
                label="Unsupported / Unverified Claims",
                count=cnt_unsupported,
                percentage=_pct(cnt_unsupported, total),
            ),
            RecurringIssueItem(
                issue_key="direct_contradictions",
                label="Direct Factual Contradictions",
                count=cnt_contradiction,
                percentage=_pct(cnt_contradiction, total),
            ),
            RecurringIssueItem(
                issue_key="low_accuracy",
                label="Low Factual Accuracy (< 5.0)",
                count=cnt_low_accuracy,
                percentage=_pct(cnt_low_accuracy, total),
            ),
            RecurringIssueItem(
                issue_key="low_relevance",
                label="Off-Topic / Low Relevance (< 6.0)",
                count=cnt_low_relevance,
                percentage=_pct(cnt_low_relevance, total),
            ),
        ],
        key=lambda item: item.count,
        reverse=True,
    )

    # Batch trends across ALL batches (chronological order)
    batch_entries_by_id: Dict[int, List[_EvaluatedEntry]] = {}
    for e in all_entries:
        if e.batch_id is not None:
            batch_entries_by_id.setdefault(e.batch_id, []).append(e)

    batch_trends: List[BatchTrendPoint] = []
    available_batches: List[BatchFilterOption] = []

    for b in batches:
        b_entries = batch_entries_by_id.get(b.id, [])
        b_cnt = len(b_entries)
        b_pass = sum(1 for e in b_entries if e.verdict_label == "Pass")
        b_needs = sum(1 for e in b_entries if e.verdict_label == "Needs Improvement")
        b_fail = sum(1 for e in b_entries if e.verdict_label == "Fail")
        b_hal = sum(1 for e in b_entries if e.hallucination_detected)

        batch_trends.append(
            BatchTrendPoint(
                batch_id=b.id,
                filename=b.filename,
                status=b.status,
                total_items=b.total_rows,
                completed_items=b_cnt,
                average_relevance=_compute_avg([e.relevance_score for e in b_entries]),
                average_accuracy=_compute_avg([e.accuracy_score for e in b_entries]),
                average_hallucination_risk=_compute_avg([e.hallucination_score for e in b_entries]),
                average_completeness=_compute_avg([e.completeness_score for e in b_entries]),
                average_overall_score=_compute_avg([e.overall_score for e in b_entries]),
                pass_count=b_pass,
                needs_improvement_count=b_needs,
                fail_count=b_fail,
                pass_rate_pct=_pct(b_pass, b_cnt),
                hallucination_frequency_pct=_pct(b_hal, b_cnt),
                created_at=b.created_at,
            )
        )
        available_batches.append(
            BatchFilterOption(
                id=b.id,
                filename=b.filename,
                status=b.status,
                completed_items=b_cnt,
                created_at=b.created_at,
            )
        )

    available_batches.reverse()  # newest first in dropdown

    return DashboardSummaryResponse(
        total_evaluated=total,
        single_count=single_count,
        batch_item_count=batch_item_count,
        total_batches=len(batches),
        pass_count=pass_cnt,
        needs_improvement_count=needs_cnt,
        fail_count=fail_cnt,
        pass_rate_pct=_pct(pass_cnt, total),
        needs_improvement_rate_pct=_pct(needs_cnt, total),
        fail_rate_pct=_pct(fail_cnt, total),
        average_relevance_score=_compute_avg(rel_scores),
        average_accuracy_score=_compute_avg(acc_scores),
        average_hallucination_score=_compute_avg(hal_scores),
        average_completeness_score=_compute_avg(comp_scores),
        average_overall_score=_compute_avg(overall_scores),
        score_distributions=score_distributions,
        hallucination_stats=hallucination_stats,
        completeness_stats=completeness_stats,
        batch_trends=batch_trends,
        recurring_issues=recurring_issues,
        available_batches=available_batches,
        records=records,
    )
