"""
web_retriever.py — Live Wikipedia & Web Evidence Fallback Retriever for Verity.

Invoked automatically by the Dynamic Evidence Engine when local ChromaDB
knowledge base evidence is insufficient (< similarity threshold) or flagged as
stale for a time-sensitive query. Uses zero-key Wikimedia and DuckDuckGo APIs
with strict timeouts and graceful offline error handling.
"""

import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import quote

import httpx

from app.core.config import LIVE_WEB_TIMEOUT_SECONDS
from app.rag.embedder import EmbeddingService, get_embedding_service
from app.rag.retriever import RetrievedEvidence

logger = logging.getLogger(__name__)

_WIKIPEDIA_API_URL = "https://en.wikipedia.org/w/api.php"
_DDG_API_URL = "https://api.duckduckgo.com/"
_USER_AGENT = "VerityAI/2.0 (AI Response Verification Platform; https://github.com/ItzSelwyn/Verity)"

_INTERROGATIVE_PREFIXES = re.compile(
    r"^\s*(?:please\s+)?(?:can you\s+)?(?:tell me\s+)?(?:explain\s+|describe\s+|define\s+|"
    r"what(?:'s| is| are| was| were)\s+(?:the\s+)?|"
    r"who(?:'s| is| are| was| were| won| invented| founded| wrote| discovered)\s+(?:the\s+)?|"
    r"where(?:'s| is| are| was| were)\s+(?:the\s+)?|"
    r"when(?:'s| is| was| were| did)\s+(?:the\s+)?|"
    r"why\s+(?:is|are|was|were|do|does|did)\s+|"
    r"how\s+(?:does|do|did|is|are|much|many)\s+)",
    re.IGNORECASE,
)


_REDACTION_TAG_RE = re.compile(r"\[[A-Z0-9_]+(?:_REDACTED|_HASH_[a-f0-9]+)\]")


def build_search_query(question: str) -> str:
    """
    Convert a natural-language question into concise search keywords while
    preserving salient entities, technical terms, and years.
    """
    q = _REDACTION_TAG_RE.sub("", question or "")
    q = re.sub(r"[?!.]+$", "", q.strip())
    if not q:
        return ""
    stripped = _INTERROGATIVE_PREFIXES.sub("", q).strip()
    candidate = stripped if len(stripped) >= 4 else q
    return re.sub(r"\s+", " ", candidate)[:200]


def _clean_html_snippet(text: str) -> str:
    """Remove HTML tags and excessive whitespace from search snippets."""
    no_tags = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", no_tags).strip()


class LiveWebRetriever:
    """
    Retrieves live reference passages from Wikipedia (primary) and DuckDuckGo
    Instant Answers (fallback), then re-ranks results semantically using MiniLM.
    """

    def __init__(
        self,
        embedder: Optional[EmbeddingService] = None,
        timeout: float = LIVE_WEB_TIMEOUT_SECONDS,
        similarity_threshold: float = 0.22,
        http_client: Optional[httpx.Client] = None,
    ):
        self.embedder = embedder or get_embedding_service()
        self.timeout = timeout
        self.similarity_threshold = similarity_threshold
        self._injected_client = http_client

    def _get_client(self) -> httpx.Client:
        if self._injected_client is not None:
            return self._injected_client
        return httpx.Client(
            timeout=self.timeout,
            headers={"User-Agent": _USER_AGENT},
            follow_redirects=True,
        )

    def search_wikipedia(
        self,
        search_query: str,
        max_results: int = 3,
    ) -> List[Dict[str, Any]]:
        """
        Query English Wikipedia API for top matching articles and extract their
        introductory factual summaries + canonical URLs.
        """
        if not search_query:
            return []

        should_close = self._injected_client is None
        client = self._get_client()
        try:
            search_resp = client.get(
                _WIKIPEDIA_API_URL,
                params={
                    "action": "query",
                    "list": "search",
                    "srsearch": search_query,
                    "srlimit": max_results,
                    "format": "json",
                    "utf8": 1,
                },
            )
            search_resp.raise_for_status()
            search_hits = search_resp.json().get("query", {}).get("search", [])
            if not search_hits:
                return []

            titles = [hit.get("title", "") for hit in search_hits if hit.get("title")]
            if not titles:
                return []

            extract_resp = client.get(
                _WIKIPEDIA_API_URL,
                params={
                    "action": "query",
                    "prop": "extracts|info",
                    "inprop": "url",
                    "exintro": 1,
                    "explaintext": 1,
                    "exsentences": 5,
                    "titles": "|".join(titles[:max_results]),
                    "format": "json",
                    "utf8": 1,
                },
            )
            extract_resp.raise_for_status()
            pages = extract_resp.json().get("query", {}).get("pages", {})

            # Preserve ranking order from search_hits
            pages_by_title = {
                (p.get("title") or "").lower(): p
                for p in pages.values()
                if isinstance(p, dict)
            }

            results: List[Dict[str, Any]] = []
            for hit in search_hits[:max_results]:
                title = hit.get("title", "")
                page = pages_by_title.get(title.lower(), {})
                extract_text = (page.get("extract") or "").strip()
                if not extract_text:
                    extract_text = _clean_html_snippet(hit.get("snippet", ""))
                if not extract_text:
                    continue

                page_id = str(page.get("pageid") or hit.get("pageid") or title.replace(" ", "_"))
                full_url = page.get("fullurl") or f"https://en.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}"
                results.append(
                    {
                        "id": f"wiki_{page_id}",
                        "title": title,
                        "text": extract_text[:1200],
                        "url": full_url,
                        "dataset_name": "live_wikipedia",
                        "source_record_id": f"wiki_{page_id}",
                    }
                )
            return results
        except Exception as exc:
            logger.warning(f"Wikipedia live lookup failed for '{search_query}': {exc}")
            return []
        finally:
            if should_close:
                client.close()

    def search_duckduckgo(self, search_query: str) -> List[Dict[str, Any]]:
        """Secondary zero-key fallback using DuckDuckGo Instant Answer API."""
        if not search_query:
            return []

        should_close = self._injected_client is None
        client = self._get_client()
        try:
            resp = client.get(
                _DDG_API_URL,
                params={
                    "q": search_query,
                    "format": "json",
                    "no_html": 1,
                    "skip_disambig": 1,
                },
            )
            resp.raise_for_status()
            data = resp.json()

            items: List[Dict[str, Any]] = []
            abstract = (data.get("AbstractText") or "").strip()
            if abstract:
                items.append(
                    {
                        "id": "ddg_abstract",
                        "title": data.get("Heading") or search_query,
                        "text": abstract[:1200],
                        "url": data.get("AbstractURL") or "",
                        "dataset_name": "live_web",
                        "source_record_id": "ddg_instant",
                    }
                )
            return items
        except Exception as exc:
            logger.warning(f"DuckDuckGo live lookup failed for '{search_query}': {exc}")
            return []
        finally:
            if should_close:
                client.close()

    def retrieve(
        self,
        question: str,
        query_override: Optional[str] = None,
        top_k: int = 3,
        evidence_role: str = "live_fallback",
    ) -> List[RetrievedEvidence]:
        """
        Fetch live Wikipedia (and DuckDuckGo fallback if needed), score semantic
        relevance against `question`, and return Ranked RetrievedEvidence items.
        """
        raw_query = (query_override or question or "").strip()
        if not raw_query:
            return []

        search_q = build_search_query(raw_query) or raw_query
        raw_hits = self.search_wikipedia(search_q, max_results=max(top_k, 3))
        if not raw_hits:
            raw_hits = self.search_duckduckgo(search_q)
        if not raw_hits:
            return []

        score_anchor = (question or raw_query).strip()
        q_emb = self.embedder.embed_text(score_anchor)
        today_iso = datetime.now(timezone.utc).date().isoformat()

        passages: List[RetrievedEvidence] = []
        for idx, hit in enumerate(raw_hits):
            text = hit["text"]
            doc_emb = self.embedder.embed_text(text)
            sim = float(sum(a * b for a, b in zip(q_emb, doc_emb)))
            sim = max(0.0, min(1.0, round(sim, 4)))
            if sim < self.similarity_threshold:
                continue

            passages.append(
                RetrievedEvidence(
                    chunk_id=hit["id"],
                    text=text,
                    similarity_score=sim,
                    dataset_name=hit["dataset_name"],
                    dataset_split="live",
                    source_record_id=hit["source_record_id"],
                    title=hit.get("title"),
                    category="Live Web Evidence",
                    chunk_index=idx,
                    content_type="live_summary",
                    source_date=today_iso,
                    freshness_status="fresh",
                    evidence_role=evidence_role,
                    source_url=hit.get("url") or None,
                    extra_metadata={"source_date": today_iso, "live_query": search_q},
                )
            )

        passages.sort(key=lambda p: p.similarity_score, reverse=True)
        return passages[:top_k]
