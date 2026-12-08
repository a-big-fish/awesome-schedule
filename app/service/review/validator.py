"""Validate the model's ReviewReport: anchor every suggestion to the resume text."""

import re

from pydantic import ValidationError

from app.model.review_report import CoverageItem, ReviewReport, ReviewSuggestion, ReviewSummary
from app.service.resume_assistant_service import ResumeContext

_SEVERITY_RANK = {"high": 0, "medium": 1, "low": 2}
MIN_ANCHOR_CHARS = 6
MAX_SUGGESTIONS = 20
MAX_COVERAGE = 12


def _compact(value: str) -> str:
    return re.sub(r"\s+", "", str(value or "")).casefold()


def _page_texts(context: ResumeContext) -> list[tuple[int, str]]:
    return [(page, _compact(text)) for page, text in sorted(context.pages.items())]


def _anchor_page(original: str, pages: list[tuple[int, str]]) -> int | None:
    needle = _compact(original)
    if len(needle) < MIN_ANCHOR_CHARS:
        return None
    for page, text in pages:
        if needle in text:
            return page
    return None


def validate_report(data: dict, context: ResumeContext) -> ReviewReport:
    """Return a report whose suggestions all quote the resume verbatim."""
    if not isinstance(data, dict):
        raise ValueError("模型没有返回有效的 JSON 对象")
    pages = _page_texts(context)
    summary_raw = data.get("summary") if isinstance(data.get("summary"), dict) else {}

    coverage: list[CoverageItem] = []
    for item in summary_raw.get("coverage") or []:
        try:
            entry = CoverageItem.model_validate(item)
        except ValidationError:
            continue
        # Only keep evidence that really appears in the resume text.
        if entry.evidence and _anchor_page(entry.evidence, pages) is None:
            entry.evidence = ""
        coverage.append(entry)

    summary = ReviewSummary(
        verdict=str(summary_raw.get("verdict") or "")[:600],
        highlights=[str(value)[:200] for value in (summary_raw.get("highlights") or [])][:6],
        risks=[str(value)[:200] for value in (summary_raw.get("risks") or [])][:6],
        coverage=coverage[:MAX_COVERAGE],
    )

    suggestions: list[ReviewSuggestion] = []
    seen: set[tuple[str, str]] = set()
    for raw in data.get("suggestions") or []:
        try:
            suggestion = ReviewSuggestion.model_validate(raw)
        except ValidationError:
            continue
        page = _anchor_page(suggestion.original, pages)
        if page is None:
            continue
        suggestion.page = page
        sample = str(suggestion.sample_improvement or "").strip()
        # Demo improvements are only meaningful for project/evidence findings.
        if suggestion.category not in {"project", "evidence"}:
            sample = ""
        else:
            sample = re.sub(r"^\s*\[?示范改进（仅作参考）\]?\s*[:：]?\s*", "", sample)
            sample = sample[:1000]
        suggestion.sample_improvement = sample
        key = (_compact(suggestion.original), _compact(suggestion.issue))
        if key in seen:
            continue
        seen.add(key)
        suggestions.append(suggestion)

    suggestions.sort(key=lambda item: (_SEVERITY_RANK.get(item.severity, 1), item.page or 0))
    report = ReviewReport(summary=summary, suggestions=suggestions[:MAX_SUGGESTIONS])
    if not report.suggestions and not report.summary.verdict:
        report.summary.verdict = "未找到可定位到原文的修改建议。"
    return report
