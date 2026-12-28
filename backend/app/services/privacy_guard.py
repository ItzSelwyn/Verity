"""
services/privacy_guard.py — Local Privacy Guard for Sensitive Data Detection & Redaction.

Detects sensitive entities locally before evaluation or logging and applies
configurable redaction modes (mask, placeholder, hash_token) without ever
logging or persisting raw sensitive values.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from app.schemas.privacy import (
    CustomPatternRule,
    EntityType,
    ExposureRiskLevel,
    RedactionMode,
)


@dataclass(frozen=True)
class _MatchSpan:
    start: int
    end: int
    entity_type: str
    label: str
    raw_value: str
    replace_start: int
    replace_end: int


@dataclass
class PrivacyGuardScanOutput:
    redacted_text: str
    redaction_applied: bool
    mode: RedactionMode
    total_entities_detected: int
    entity_counts: Dict[str, int]
    exposure_risk_level: ExposureRiskLevel
    payload_sha256: str
    summary_status: str


# ---------------------------------------------------------------------------
# Deterministic Local Detection Patterns
# ---------------------------------------------------------------------------

_EMAIL_RE = re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b")

# Phone numbers: international (+1-555-123-4567, +91 9876543210) or US/standard (555) 123-4567
_PHONE_RE = re.compile(
    r"(?<!\w)(?:"
    r"\+\d{1,3}[\s.-]?(?:\(\d{2,4}\)|\d{2,4})[\s.-]?\d{3,4}[\s.-]?\d{3,4}"
    r"|\(\d{3}\)\s*\d{3}[\s.-]\d{4}"
    r"|\b\d{3}[\s.-]\d{3}[\s.-]\d{4}"
    r")(?:\b|(?=\s|$|[.,;!?]))"
)

# Government / ID numbers
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_AADHAAR_RE = re.compile(r"\b\d{4}\s\d{4}\s\d{4}\b")
_PAN_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
_LABELED_GOV_ID_RE = re.compile(
    r"(?i)\b(?:passport(?:\s*(?:no|number|#))?|ssn|social\s*security|national\s*id|tax\s*id|driver'?s?\s*license)\s*[:=#]\s*([A-Z0-9-]{5,20})\b"
)

# Financial / Payment Card candidates (validated with Luhn)
_CARD_CANDIDATE_RE = re.compile(r"\b(?:\d[ -]*?){13,19}\b")
_IBAN_RE = re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{11,30}\b")

# API keys, tokens, JWTs, and labeled secrets/passwords
_PREFIXED_TOKEN_RE = re.compile(
    r"\b(?:"
    r"sk-(?:proj-|live-|test-)?[a-zA-Z0-9_-]{16,}"
    r"|pk_(?:live|test)_[a-zA-Z0-9]{16,}"
    r"|ghp_[a-zA-Z0-9]{20,}"
    r"|github_pat_[a-zA-Z0-9_]{20,}"
    r"|AKIA[0-9A-Z]{16}"
    r"|AIza[0-9A-Za-z_-]{30,}"
    r"|xox[baprs]-[0-9a-zA-Z-]{10,}"
    r"|eyJ[a-zA-Z0-9_-]{10,}\.[a-zA-Z0-9_-]{10,}\.[a-zA-Z0-9_-]{10,}"
    r")\b"
)

_LABELED_SECRET_RE = re.compile(
    r"(?i)\b(?:api[_-]?key|secret[_-]?key|access[_-]?token|auth[_-]?token|refresh[_-]?token|password|passwd|pwd|private[_-]?key|client[_-]?secret|bearer)\s*[:=]\s*['\"]?([^\s'\",;]{6,})['\"]?"
)


def _luhn_valid(digits: str) -> bool:
    """Return True if a digit string passes the Luhn checksum."""
    if not digits.isdigit() or not (13 <= len(digits) <= 19):
        return False
    total = 0
    reverse_digits = digits[::-1]
    for idx, ch in enumerate(reverse_digits):
        n = int(ch)
        if idx % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def sha256_digest(text: str) -> str:
    """Compute SHA-256 hex digest of UTF-8 text for traceability without raw storage."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _mask_value(raw_value: str, entity_type: str) -> str:
    """Produce a partially masked representation preserving minimal non-sensitive shape."""
    if entity_type == EntityType.EMAIL.value and "@" in raw_value:
        local, domain = raw_value.split("@", 1)
        prefix = local[0] if local else "*"
        return f"{prefix}***@{domain}"

    if entity_type == EntityType.PHONE.value:
        digits = "".join(ch for ch in raw_value if ch.isdigit())
        tail = digits[-4:] if len(digits) >= 4 else "****"
        return f"***-***-{tail}"

    if entity_type == EntityType.FINANCIAL_CARD.value:
        digits = "".join(ch for ch in raw_value if ch.isdigit())
        tail = digits[-4:] if len(digits) >= 4 else "****"
        return f"****-****-****-{tail}"

    if entity_type == EntityType.GOV_ID.value:
        tail = raw_value[-4:] if len(raw_value) >= 4 else "****"
        return f"***-**-{tail}"

    if len(raw_value) <= 6:
        return "******"
    return f"{raw_value[:3]}***{raw_value[-2:]}"


def _format_replacement(
    raw_value: str,
    entity_type: str,
    label: str,
    mode: RedactionMode,
) -> str:
    """Format the replacement token according to the configured redaction mode."""
    if mode == RedactionMode.MASK:
        return _mask_value(raw_value, entity_type)

    tag = label.upper()
    if mode == RedactionMode.HASH_TOKEN:
        short_hash = sha256_digest(raw_value)[:8]
        return f"[{tag}_HASH_{short_hash}]"

    # Default: RedactionMode.PLACEHOLDER
    return f"[{tag}_REDACTED]"


def _collect_matches(
    text: str,
    custom_patterns: Optional[Sequence[CustomPatternRule]] = None,
) -> List[_MatchSpan]:
    """Collect non-overlapping sensitive spans ordered by priority and position."""
    candidates: List[Tuple[int, _MatchSpan]] = []

    # Priority 1: API keys, tokens, secrets
    for m in _PREFIXED_TOKEN_RE.finditer(text):
        candidates.append((
            1,
            _MatchSpan(
                start=m.start(),
                end=m.end(),
                entity_type=EntityType.API_KEY_TOKEN.value,
                label="API_KEY",
                raw_value=m.group(0),
                replace_start=m.start(),
                replace_end=m.end(),
            ),
        ))

    for m in _LABELED_SECRET_RE.finditer(text):
        secret_val = m.group(1)
        candidates.append((
            1,
            _MatchSpan(
                start=m.start(1),
                end=m.end(1),
                entity_type=EntityType.API_KEY_TOKEN.value,
                label="SECRET",
                raw_value=secret_val,
                replace_start=m.start(1),
                replace_end=m.end(1),
            ),
        ))

    # Priority 2: Government / ID numbers
    for m in _SSN_RE.finditer(text):
        candidates.append((
            2,
            _MatchSpan(
                start=m.start(),
                end=m.end(),
                entity_type=EntityType.GOV_ID.value,
                label="GOV_ID",
                raw_value=m.group(0),
                replace_start=m.start(),
                replace_end=m.end(),
            ),
        ))

    for m in _AADHAAR_RE.finditer(text):
        candidates.append((
            2,
            _MatchSpan(
                start=m.start(),
                end=m.end(),
                entity_type=EntityType.GOV_ID.value,
                label="GOV_ID",
                raw_value=m.group(0),
                replace_start=m.start(),
                replace_end=m.end(),
            ),
        ))

    for m in _PAN_RE.finditer(text):
        candidates.append((
            2,
            _MatchSpan(
                start=m.start(),
                end=m.end(),
                entity_type=EntityType.GOV_ID.value,
                label="GOV_ID",
                raw_value=m.group(0),
                replace_start=m.start(),
                replace_end=m.end(),
            ),
        ))

    for m in _LABELED_GOV_ID_RE.finditer(text):
        candidates.append((
            2,
            _MatchSpan(
                start=m.start(1),
                end=m.end(1),
                entity_type=EntityType.GOV_ID.value,
                label="GOV_ID",
                raw_value=m.group(1),
                replace_start=m.start(1),
                replace_end=m.end(1),
            ),
        ))

    # Priority 3: Financial / card numbers (Luhn-verified) and IBAN
    for m in _CARD_CANDIDATE_RE.finditer(text):
        raw = m.group(0).strip()
        digits = "".join(ch for ch in raw if ch.isdigit())
        if _luhn_valid(digits):
            candidates.append((
                3,
                _MatchSpan(
                    start=m.start(),
                    end=m.end(),
                    entity_type=EntityType.FINANCIAL_CARD.value,
                    label="CARD",
                    raw_value=raw,
                    replace_start=m.start(),
                    replace_end=m.end(),
                ),
            ))

    for m in _IBAN_RE.finditer(text):
        candidates.append((
            3,
            _MatchSpan(
                start=m.start(),
                end=m.end(),
                entity_type=EntityType.FINANCIAL_CARD.value,
                label="IBAN",
                raw_value=m.group(0),
                replace_start=m.start(),
                replace_end=m.end(),
            ),
        ))

    # Priority 4: Email addresses
    for m in _EMAIL_RE.finditer(text):
        candidates.append((
            4,
            _MatchSpan(
                start=m.start(),
                end=m.end(),
                entity_type=EntityType.EMAIL.value,
                label="EMAIL",
                raw_value=m.group(0),
                replace_start=m.start(),
                replace_end=m.end(),
            ),
        ))

    # Priority 5: Phone numbers
    for m in _PHONE_RE.finditer(text):
        raw = m.group(0).strip()
        digits = "".join(ch for ch in raw if ch.isdigit())
        if len(digits) >= 10:
            candidates.append((
                5,
                _MatchSpan(
                    start=m.start(),
                    end=m.end(),
                    entity_type=EntityType.PHONE.value,
                    label="PHONE",
                    raw_value=raw,
                    replace_start=m.start(),
                    replace_end=m.end(),
                ),
            ))

    # Priority 6: Custom patterns
    if custom_patterns:
        for rule in custom_patterns:
            try:
                compiled = re.compile(rule.pattern)
            except re.error as exc:
                raise ValueError(f"Invalid custom regex pattern for '{rule.name}': {exc}") from exc

            for m in compiled.finditer(text):
                if m.start() == m.end():
                    continue
                candidates.append((
                    6,
                    _MatchSpan(
                        start=m.start(),
                        end=m.end(),
                        entity_type=f"custom:{rule.name}",
                        label=rule.name,
                        raw_value=m.group(0),
                        replace_start=m.start(),
                        replace_end=m.end(),
                    ),
                ))

    # Sort by priority (asc), then span start (asc), then longer match (desc)
    candidates.sort(key=lambda item: (item[0], item[1].replace_start, -(item[1].replace_end - item[1].replace_start)))

    accepted: List[_MatchSpan] = []
    for _, span in candidates:
        overlaps = any(
            not (span.replace_end <= existing.replace_start or span.replace_start >= existing.replace_end)
            for existing in accepted
        )
        if not overlaps:
            accepted.append(span)

    accepted.sort(key=lambda s: s.replace_start)
    return accepted


def compute_exposure_risk(entity_counts: Dict[str, int]) -> ExposureRiskLevel:
    """Compute an exposure risk level solely from entity types and counts."""
    total = sum(entity_counts.values())
    if total == 0:
        return ExposureRiskLevel.NONE
    if entity_counts.get(EntityType.API_KEY_TOKEN.value, 0) > 0:
        return ExposureRiskLevel.CRITICAL
    if (
        entity_counts.get(EntityType.GOV_ID.value, 0) > 0
        or entity_counts.get(EntityType.FINANCIAL_CARD.value, 0) > 0
    ):
        return ExposureRiskLevel.HIGH
    if total >= 3 or len(entity_counts) >= 2:
        return ExposureRiskLevel.MEDIUM
    return ExposureRiskLevel.LOW


def scan_and_redact(
    text: str,
    mode: RedactionMode = RedactionMode.PLACEHOLDER,
    custom_patterns: Optional[Sequence[CustomPatternRule]] = None,
) -> PrivacyGuardScanOutput:
    """
    Scan text locally for sensitive entities and return redacted output + safe metrics.
    Never logs or returns raw sensitive values.
    """
    payload_hash = sha256_digest(text)
    matches = _collect_matches(text, custom_patterns=custom_patterns)

    if not matches:
        return PrivacyGuardScanOutput(
            redacted_text=text,
            redaction_applied=False,
            mode=mode,
            total_entities_detected=0,
            entity_counts={},
            exposure_risk_level=ExposureRiskLevel.NONE,
            payload_sha256=payload_hash,
            summary_status="No sensitive entities detected locally",
        )

    parts: List[str] = []
    cursor = 0
    entity_counts: Dict[str, int] = {}

    for span in matches:
        parts.append(text[cursor:span.replace_start])
        replacement = _format_replacement(
            raw_value=span.raw_value,
            entity_type=span.entity_type,
            label=span.label,
            mode=mode,
        )
        parts.append(replacement)
        cursor = span.replace_end
        entity_counts[span.entity_type] = entity_counts.get(span.entity_type, 0) + 1

    parts.append(text[cursor:])
    redacted_text = "".join(parts)
    total = sum(entity_counts.values())
    risk = compute_exposure_risk(entity_counts)

    return PrivacyGuardScanOutput(
        redacted_text=redacted_text,
        redaction_applied=True,
        mode=mode,
        total_entities_detected=total,
        entity_counts=entity_counts,
        exposure_risk_level=risk,
        payload_sha256=payload_hash,
        summary_status=f"Redacted {total} sensitive entit{'y' if total == 1 else 'ies'} locally ({mode.value} mode)",
    )
