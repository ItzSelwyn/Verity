"""
freshness.py — Temporal Knowledge Decay & Evidence Freshness Assessment for Verity.

Classifies whether a user query is time-sensitive vs. timeless, tracks source
provenance dates across indexed datasets and live web passages, computes temporal
decay scores, and flags stale reference evidence so live retrieval can refresh it.
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from app.core.config import FRESHNESS_STALE_DAYS

# Known baseline publication / snapshot dates for indexed benchmark corpora
DATASET_SOURCE_DATES: Dict[str, str] = {
    "squad": "2016-06-01",
    "squad_v1": "2016-06-01",
    "truthfulqa": "2021-09-01",
    "curated_facts": "2026-01-01",
    "verified_reference": "2026-01-01",
}

_TIME_SENSITIVE_KEYWORDS = re.compile(
    r"\b(?:current|currently|latest|now|today|present|recent|recently|modern|"
    r"incumbent|this year|this month|right now|up[- ]to[- ]date|newest|"
    r"still alive|alive today|as of)\b",
    re.IGNORECASE,
)

_VOLATILE_ENTITY_ROLE_PATTERN = re.compile(
    r"\bwho\s+(?:is|are)\s+(?:the\s+)?(?:prime\s+minister|president|ceo|"
    r"chief\s+executive|governor|mayor|chancellor|king|monarch|leader|coach|"
    r"captain|chairperson|chairman|minister|director)\b",
    re.IGNORECASE,
)

_VOLATILE_METRIC_PATTERN = re.compile(
    r"\b(?:population\s+of|gdp\s+of|net\s+worth|market\s+cap|stock\s+price|"
    r"share\s+price|price\s+of|exchange\s+rate|winner\s+of\s+(?:202[2-9]|203\d))\b",
    re.IGNORECASE,
)

_YEAR_PATTERN = re.compile(r"\b(1[0-9]{3}|20[0-9]{2})\b")


@dataclass
class TemporalIntent:
    """Result of classifying whether a question depends on recent/changing facts."""
    is_time_sensitive: bool
    label: str  # "time_sensitive" | "timeless"
    reason: str
    detected_years: List[int] = field(default_factory=list)


@dataclass
class EvidenceFreshnessAssessment:
    """Freshness evaluation for a single reference passage against a query."""
    freshness_status: str  # "fresh" | "timeless" | "stale" | "unknown"
    source_date: Optional[str]
    age_days: Optional[int]
    decay_factor: float  # 1.0 = fully fresh/timeless; lower = stronger decay
    temporal_intent: TemporalIntent
    warning: Optional[str] = None


def parse_iso_date(value: Optional[str]) -> Optional[date]:
    """Safely parse YYYY-MM-DD or full ISO-8601 timestamp into a date object."""
    if not value or not isinstance(value, str):
        return None
    cleaned = value.strip()
    try:
        return datetime.fromisoformat(cleaned.replace("Z", "+00:00")).date()
    except ValueError:
        match = re.match(r"^(\d{4}-\d{2}-\d{2})", cleaned)
        if match:
            try:
                return date.fromisoformat(match.group(1))
            except ValueError:
                return None
    return None


def classify_temporal_intent(
    question: str,
    reference_date: Optional[date] = None,
) -> TemporalIntent:
    """
    Determine whether the submitted question asks about time-sensitive / mutable
    information or timeless / historical facts.
    """
    q = (question or "").strip()
    ref_today = reference_date or datetime.now(timezone.utc).date()
    years = sorted({int(y) for y in _YEAR_PATTERN.findall(q)})

    if _TIME_SENSITIVE_KEYWORDS.search(q):
        return TemporalIntent(
            is_time_sensitive=True,
            label="time_sensitive",
            reason="Prompt uses explicit recency or present-state phrasing (e.g., current/latest/today).",
            detected_years=years,
        )

    recent_years = [y for y in years if y >= max(2022, ref_today.year - 4)]
    if recent_years:
        return TemporalIntent(
            is_time_sensitive=True,
            label="time_sensitive",
            reason=f"Prompt references recent year(s) ({', '.join(map(str, recent_years))}) beyond static benchmark snapshots.",
            detected_years=years,
        )

    if _VOLATILE_ENTITY_ROLE_PATTERN.search(q):
        # Historical anchors like "Who is the president in 1995" stay timeless
        historical_years = [y for y in years if y < 2020]
        if not historical_years:
            return TemporalIntent(
                is_time_sensitive=True,
                label="time_sensitive",
                reason="Prompt asks for a present-tense officeholder or leadership role that changes over time.",
                detected_years=years,
            )

    if _VOLATILE_METRIC_PATTERN.search(q):
        historical_years = [y for y in years if y < 2020]
        if not historical_years:
            return TemporalIntent(
                is_time_sensitive=True,
                label="time_sensitive",
                reason="Prompt queries mutable quantitative metrics (population, prices, or recent awards).",
                detected_years=years,
            )

    if years and all(y < 2020 for y in years):
        return TemporalIntent(
            is_time_sensitive=False,
            label="timeless",
            reason=f"Prompt anchors on historical year(s) ({', '.join(map(str, years))}).",
            detected_years=years,
        )

    return TemporalIntent(
        is_time_sensitive=False,
        label="timeless",
        reason="Prompt targets stable factual, geographical, or scientific knowledge.",
        detected_years=years,
    )


def resolve_source_date(
    dataset_name: str,
    extra_metadata: Optional[Dict[str, Any]] = None,
    reference_date: Optional[date] = None,
) -> Optional[str]:
    """Resolve an ISO publication/snapshot date string for an evidence source."""
    if extra_metadata:
        for key in ("source_date", "published_date", "indexed_at"):
            val = extra_metadata.get(key)
            if isinstance(val, str) and parse_iso_date(val) is not None:
                return parse_iso_date(val).isoformat()

    ds_key = (dataset_name or "").strip().lower()
    if ds_key in ("live_wikipedia", "live_web"):
        return (reference_date or datetime.now(timezone.utc).date()).isoformat()

    return DATASET_SOURCE_DATES.get(ds_key)


def assess_evidence_freshness(
    question: str,
    dataset_name: str,
    extra_metadata: Optional[Dict[str, Any]] = None,
    stale_threshold_days: int = FRESHNESS_STALE_DAYS,
    reference_date: Optional[date] = None,
) -> EvidenceFreshnessAssessment:
    """
    Evaluate whether an evidence passage is fresh, timeless, or stale relative to
    the temporal nature of the prompt.
    """
    ref_today = reference_date or datetime.now(timezone.utc).date()
    intent = classify_temporal_intent(question, reference_date=ref_today)
    ds_key = (dataset_name or "").strip().lower()

    source_date_str = resolve_source_date(ds_key, extra_metadata, reference_date=ref_today)
    parsed_date = parse_iso_date(source_date_str)
    age_days: Optional[int] = (ref_today - parsed_date).days if parsed_date else None
    if age_days is not None and age_days < 0:
        age_days = 0

    # Live web/Wikipedia or user-provided ground truth are fresh
    if ds_key in ("live_wikipedia", "live_web", "reference_answer", "source_document"):
        return EvidenceFreshnessAssessment(
            freshness_status="fresh",
            source_date=source_date_str or ref_today.isoformat(),
            age_days=age_days if age_days is not None else 0,
            decay_factor=1.0,
            temporal_intent=intent,
            warning=None,
        )

    if not intent.is_time_sensitive:
        return EvidenceFreshnessAssessment(
            freshness_status="timeless",
            source_date=source_date_str,
            age_days=age_days,
            decay_factor=1.0,
            temporal_intent=intent,
            warning=None,
        )

    # Time-sensitive prompt evaluated against dated local/benchmark data
    if age_days is None:
        return EvidenceFreshnessAssessment(
            freshness_status="unknown",
            source_date=None,
            age_days=None,
            decay_factor=0.65,
            temporal_intent=intent,
            warning="Time-sensitive query matched evidence without a verified publication date.",
        )

    if age_days > stale_threshold_days:
        years_old = round(age_days / 365.25, 1)
        decay_factor = round(max(0.35, 1.0 - min(0.65, (age_days - stale_threshold_days) / 3650.0)), 2)
        return EvidenceFreshnessAssessment(
            freshness_status="stale",
            source_date=source_date_str,
            age_days=age_days,
            decay_factor=decay_factor,
            temporal_intent=intent,
            warning=(
                f"Stale evidence warning: '{dataset_name}' snapshot ({source_date_str}, ~{years_old} yrs old) "
                f"may be outdated for a time-sensitive query."
            ),
        )

    return EvidenceFreshnessAssessment(
        freshness_status="fresh",
        source_date=source_date_str,
        age_days=age_days,
        decay_factor=1.0,
        temporal_intent=intent,
        warning=None,
    )
