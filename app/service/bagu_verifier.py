"""Evidence-based verification for 八股 cards.

No LLM confidence is trusted: a point is supported only by an evidence record
fetched from an allowed source. Cards without enough reliable evidence stay DRAFT.
"""

from __future__ import annotations

import html
import json
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import httpx

from app.model.bagu_card import BaguAnswerPoint, BaguCard, BaguEvidence, EvidenceKind


RELIABLE_KINDS = {"official_docs", "source_code", "rfc", "textbook"}
OFFICIAL_DOMAINS = {
    "mysql": ("dev.mysql.com", "docs.oracle.com"),
    "redis": ("redis.io", "docs.redis.io"),
    "jvm": ("docs.oracle.com", "openjdk.org", "docs.openjdk.org"),
    "java": ("docs.oracle.com", "openjdk.org", "docs.openjdk.org"),
    "java_concurrency": ("docs.oracle.com", "openjdk.org"),
    "spring": ("docs.spring.io",),
    "mybatis": ("mybatis.org",),
    "message_queue": ("kafka.apache.org", "rocketmq.apache.org", "rabbitmq.com"),
    "network": ("rfc-editor.org", "www.rfc-editor.org", "developer.mozilla.org"),
    "os": ("man7.org", "docs.kernel.org", "www.kernel.org"),
    "agent": ("docs.anthropic.com", "platform.openai.com"),
    "rag": ("arxiv.org",),
    "llm": ("arxiv.org", "platform.openai.com"),
}


class EvidenceCollector(Protocol):
    def collect(self, card: BaguCard, point: BaguAnswerPoint) -> list[BaguEvidence]: ...


class FileEvidenceCollector:
    """Read evidence gathered by the offline research step (tests or reviewed runs)."""

    def __init__(self, path: Path | str) -> None:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        self.by_hash: dict[str, dict[str, list[dict]]] = payload.get("cards", {})

    def collect(self, card: BaguCard, point: BaguAnswerPoint) -> list[BaguEvidence]:
        entries = self.by_hash.get(card.content_hash, {}).get(point.point_id, [])
        return [BaguEvidence(point_id=point.point_id, **entry) for entry in entries]


class HttpSearchCollector:
    """Minimal SearXNG JSON adapter; intentionally separate from AI model config."""

    def __init__(self, base_url: str, timeout: float = 15.0, api_key: str = "",
                 max_queries: int = 30) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.api_key = api_key
        self.max_queries = max_queries
        self.used_queries = 0

    def _search(self, query: str, limit: int = 5) -> list[dict]:
        if self.used_queries >= self.max_queries:
            return []
        self.used_queries += 1
        headers = {"Accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        error: Exception | None = None
        for attempt in range(3):
            try:
                response = httpx.get(f"{self.base_url}/search",
                                     params={"q": query, "format": "json"},
                                     headers=headers, timeout=self.timeout)
                response.raise_for_status()
                return response.json().get("results", [])[:limit]
            except (httpx.HTTPError, ValueError) as exc:
                error = exc
                if attempt < 2:
                    time.sleep(0.4 * (attempt + 1))
        raise error or RuntimeError("search failed")

    def collect(self, card: BaguCard, point: BaguAnswerPoint) -> list[BaguEvidence]:
        query = f"{card.technology} {card.topic} {point.text} official documentation"
        evidence = []
        for result in self._search(query):
            url = result.get("url", "")
            if not url or not _allowed(card.technology, url):
                continue
            try:
                page = httpx.get(url, timeout=self.timeout, follow_redirects=True).text
            except httpx.HTTPError:
                continue
            text = _plain_text(page)
            if not _token_match(text, point.text):
                continue
            evidence.append(BaguEvidence(
                evidence_id=f"{card.card_id}-{point.point_id}-{len(evidence) + 1}",
                point_id=point.point_id,
                url=url,
                title=html.unescape(result.get("title", "")),
                snippet=_snippet(text, point.text),
                source_type=_kind(url),
                technical_version=card.technical_version,
                supports="supports",
            ))
        return evidence


def _plain_text(page: str) -> str:
    text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", page, flags=re.I | re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def _allowed(technology: str, url: str) -> bool:
    domains = OFFICIAL_DOMAINS.get(technology, ())
    return any(domain in url for domain in domains)


def _kind(url: str) -> EvidenceKind:
    if "rfc-editor.org" in url:
        return "rfc"
    if "github.com" in url:
        return "source_code"
    if any(domain in url for domains in OFFICIAL_DOMAINS.values() for domain in domains):
        return "official_docs"
    if "docs." in url or "developer.mozilla.org" in url:
        return "official_docs"
    return "article"


def _tokens(text: str) -> set[str]:
    tokens = {token for token in re.findall(r"[A-Za-z0-9_]{3,}", text.casefold())}
    for sequence in re.findall(r"[\u4e00-\u9fff]+", text):
        tokens.update(sequence[index:index + 2] for index in range(max(1, len(sequence) - 1)))
    return tokens


def _token_match(text: str, point: str) -> bool:
    wanted = _tokens(point)
    return bool(wanted) and len(wanted & _tokens(text)) >= max(1, min(3, len(wanted) // 3))


def _snippet(text: str, point: str, size: int = 240) -> str:
    position = text.casefold().find(point.casefold()[:20])
    if position < 0:
        return text[:size]
    return text[max(0, position - 60):position + size]


@dataclass
class VerifyResult:
    card: BaguCard
    supported_points: int
    reliable_points: int
    status: str


class BaguVerifier:
    def verify(self, card: BaguCard, collector: EvidenceCollector) -> VerifyResult:
        if card.manual_edited:
            return VerifyResult(card, 0, 0, card.verification_status)
        if not card.answer_points:
            card.verification_status = "RAW"
            return VerifyResult(card, 0, 0, "RAW")
        supported = reliable = 0
        conflicts = False
        required_points = [point for point in card.answer_points if point.required] or card.answer_points
        for point in card.answer_points:
            evidence = collector.collect(card, point)
            reliable_evidence = [item for item in evidence if item.source_type in RELIABLE_KINDS]
            supporting = [item for item in reliable_evidence if item.supports == "supports"]
            point.evidence = evidence
            if reliable_evidence and any(item.supports == "contradicts" for item in reliable_evidence):
                point.status = "conflicted"
                conflicts = True
            elif supporting:
                point.status = "supported"
                if point.required:
                    supported += 1
                    reliable += 1
            else:
                point.status = "unverified"
        card.evidence_refs = [item.evidence_id for point in card.answer_points for item in point.evidence]
        if conflicts:
            card.verification_status = "CONFLICTED"
        elif required_points and supported == len(required_points):
            card.verification_status = "VERIFIED"
        else:
            card.verification_status = "DRAFT"
        return VerifyResult(card, supported, reliable, card.verification_status)
