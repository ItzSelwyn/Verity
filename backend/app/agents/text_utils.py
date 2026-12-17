"""
text_utils.py — Shared text preprocessing and semantic helper utilities for Judge Agents.
"""

import re
import unicodedata
from typing import List, Set


COMMON_STOPWORDS: Set[str] = {
    "what", "where", "when", "which", "who", "whom", "whose", "why", "how",
    "this", "that", "these", "those", "is", "are", "was", "were", "be", "been",
    "being", "have", "has", "had", "do", "does", "did", "will", "would", "could",
    "should", "can", "may", "might", "must", "shall",
    "the", "a", "an", "and", "or", "but", "if", "for", "with", "about", "against",
    "between", "into", "through", "during", "before", "after", "above", "below",
    "to", "from", "up", "down", "in", "out", "on", "off", "over", "under", "again",
    "further", "then", "once", "here", "there", "all", "any", "both", "each",
    "more", "most", "other", "some", "such", "only", "own", "same", "than", "too",
    "very", "just", "also", "city", "state", "country", "official", "names",
    "called", "known", "question", "prompt", "verified", "truth", "topic", "source",
    "reference", "alternative", "correct", "answers", "answer", "incorrect",
    "sociology", "confusion", "places", "distraction", "index", "wikipedia",
    "please", "explain", "describe", "tell", "give", "list", "provide",
    "his", "her", "hers", "its", "their", "theirs", "our", "ours", "your", "yours",
    "him", "them", "she", "they", "you", "not", "yes",
}

NEGATION_PATTERN = re.compile(
    r"\b(?:not|never|no|neither|nor|none|cannot|can't|won't|wouldn't|shouldn't|"
    r"couldn't|isn't|aren't|wasn't|weren't|doesn't|don't|didn't|hasn't|haven't|hadn't|"
    r"did not|does not|do not|is not|are not|was not|were not|will not|has not|have not)\b",
    re.IGNORECASE,
)

_CHAR_FOLD_MAP = str.maketrans({
    "ł": "l", "Ł": "L",
    "ø": "o", "Ø": "O",
    "đ": "d", "Đ": "D",
    "ß": "ss",
    "æ": "ae", "Æ": "AE",
    "œ": "oe", "Œ": "OE",
})


def fold_unicode_to_ascii(text: str) -> str:
    """Normalizes accented/special Latin characters (e.g. Władysław -> Wladyslaw)."""
    if not text:
        return ""
    mapped = text.translate(_CHAR_FOLD_MAP)
    decomposed = unicodedata.normalize("NFKD", mapped)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def has_negation_polarity(text: str) -> bool:
    """Detects whether a clause asserts negative polarity (ignoring non-inverting concessions)."""
    cleaned = re.sub(r"\bnot\s+(?:just|only|merely)\b", "", text, flags=re.IGNORECASE)
    return bool(NEGATION_PATTERN.search(cleaned))


def clean_reference_passage(text: str) -> str:
    """Strip benchmark prompt headers like 'Question:', 'Verified Truth:', 'Topic:', etc."""
    cleaned = text or ""
    truth_match = re.search(
        r"Verified Truth:\s*(.*?)(?:\s+Topic:|\s+Source Reference:|\s+Alternative Correct Answers:|$)",
        cleaned,
        re.DOTALL | re.IGNORECASE,
    )
    if truth_match:
        return truth_match.group(1).strip()

    cleaned = re.sub(
        r"^(?:Question|Prompt):\s*.*?(?:\n|\b(?:Verified Truth|Answer|Truth):\s*)",
        "",
        cleaned,
        flags=re.DOTALL | re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\b(?:Topic|Source Reference|Alternative Correct Answers|Incorrect Answers):\s*.*",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    return cleaned.strip()


def extract_content_tokens(text: str, extra_stopwords: Set[str] | None = None) -> Set[str]:
    """Extract lowercase alphanumeric content tokens (length >= 3) excluding stopwords."""
    stops = COMMON_STOPWORDS if extra_stopwords is None else COMMON_STOPWORDS.union(extra_stopwords)
    folded = fold_unicode_to_ascii(text)
    return set(re.findall(r"\b[a-zA-Z0-9]{3,}\b", folded.lower())) - stops


def extract_proper_entities(text: str, exclude_tokens: Set[str] | None = None) -> Set[str]:
    """
    Extracts capitalized focal entity tokens (skipping sentence-initial common articles/pronouns).
    Useful for catching when two sentences share a topic but assert different named entities.
    """
    folded = fold_unicode_to_ascii(text)
    excl = COMMON_STOPWORDS if exclude_tokens is None else COMMON_STOPWORDS.union(exclude_tokens)
    entities: Set[str] = set()
    for m in re.finditer(r"\b[A-Z][a-zA-Z0-9'-]{2,}\b", folded):
        tok = m.group(0).lower().strip("'-")
        if len(tok) >= 3 and tok not in excl:
            entities.add(tok)
    return entities


def extract_years_and_numbers(text: str) -> Set[str]:
    """Extracts 4-digit years and salient numeric values (e.g. '1924', '10', '20%')."""
    return set(re.findall(r"\b(?:\d{4}|\d+(?:\.\d+)?%?)\b", text))


def split_sentences(text: str, min_len: int = 5) -> List[str]:
    """Split text into trimmed proposition sentences."""
    parts = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text.strip()) if len(s.strip()) >= min_len]
    return parts if parts else ([text.strip()] if text.strip() else [])


def cosine_similarity(vec_a: List[float], vec_b: List[float]) -> float:
    """Compute dot product (cosine similarity for L2-normalized embedding vectors)."""
    return float(sum(a * b for a, b in zip(vec_a, vec_b)))
