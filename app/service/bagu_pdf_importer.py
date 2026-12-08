"""Import 小林coding Q&A PDFs into standard bagu cards (task A extension).

The PDFs are curated Q&A rather than a generic knowledge base. Text is extracted
with PyMuPDF, question headings are detected from font size, and answers are kept
verbatim between headings. No LLM classification or answer rewriting is used.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import pymupdf

from app.model.bagu_card import BaguEvidence
from app.service.bagu_parser import ParsedDocument, _card

PROCESSING_VERSION = "bagu-pdf-v1"
SOURCE_URL = "https://www.xiaolincoding.com/interview/"
SOURCE_TITLE = "小林coding 八股面试题汇总"
PAGE_NOISE = re.compile(
    r"^\s*(?:\d{1,4}|●|\u3000|from\s+xiaolincoding\.com|"
    r"小林八股面试试题汇总|求职辅导训练营|面试必备)\s*$",
    re.IGNORECASE,
)
TOC_NOISE = re.compile(r"面试题名称|题目数量|字数统计")
AD_NOISE = re.compile(r"训练营|公众号|扫码|加群|微信号|点击\s*了解|offer\s*收割机", re.IGNORECASE)
JUNK_QUESTION = re.compile(
    r"推荐学习|年度总结|我又坚持|^AI Agent 项目$|^AI 项目$|^项目$|^介绍$|^前言$|^总结$",
    re.IGNORECASE,
)
SECTION_NOISE = {
    "Java面试篇", "C++面试篇", "数据库面试篇", "计算机基础面试篇",
    "消息队列面试篇", "分布式面试篇", "系统设计面试篇", "工具命令面试篇",
    "测试开发面试篇", "扩充面试篇", "小林八股面试题汇总", "求职辅导训练营",
    "面试必备", "前言",
}


@dataclass(frozen=True)
class PdfLine:
    page: int
    text: str
    size: float
    char_start: int
    char_end: int


@dataclass(frozen=True)
class ParseProfile:
    question_min: float = 15.8
    question_max: float = 17.2
    section_min: float = 29.0
    verified_source: bool = True


PROFILES: dict[str, ParseProfile] = {
    "30道Linux命令+Git面试题-小林coding-v2.0.pdf": ParseProfile(
        question_min=18.2, question_max=18.9, section_min=29.0),
    "大厂后端面试真题-小林coding-白色.pdf": ParseProfile(
        question_min=15.5, question_max=16.4, section_min=17.8,
        verified_source=False),
}
DEFAULT_PROFILE = ParseProfile()
SKIP_FILES = {
    "大厂后端面试真题-小林coding.pdf",  # duplicate colour/font variant
}


def _clean(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    return re.sub(r"\s+", " ", text).strip()


def _join_question(parts: list[str]) -> str:
    text = " ".join(part.strip() for part in parts if part.strip())
    text = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", text)
    return re.sub(r"\s+", " ", text).strip()


def extract_pdf_lines(path: Path) -> list[PdfLine]:
    lines: list[PdfLine] = []
    cursor = 0
    with pymupdf.open(path) as pdf:
        for page_index, page in enumerate(pdf):
            for block in page.get_text("dict").get("blocks", []):
                for line in block.get("lines", []):
                    spans = line.get("spans", [])
                    text = _clean("".join(span.get("text", "") for span in spans))
                    if not text:
                        continue
                    size = max((float(span.get("size", 0) or 0) for span in spans),
                               default=0.0)
                    # Accumulate a stable synthetic offset over normalized lines.
                    start = cursor
                    cursor += len(text) + 1
                    lines.append(PdfLine(page=page_index + 1, text=text,
                                         size=round(size, 1), char_start=start,
                                         char_end=start + len(text)))
    return lines


def _source_evidence(card_id: str, point_id: str, text: str,
                     technical_version: str | None) -> BaguEvidence:
    return BaguEvidence(
        evidence_id=f"{card_id}-{point_id}-source",
        point_id=point_id,
        url=SOURCE_URL,
        title=SOURCE_TITLE,
        snippet=text[:500],
        source_type="textbook",
        technical_version=technical_version,
        supports="supports",
    )


def mark_source_verified(card) -> None:
    """Attach the PDF source as textbook evidence and mark points supported.

    The user explicitly confirmed this Q&A collection is correct; this function
    preserves that provenance without asking an LLM to certify the content.
    """
    refs = []
    for point in card.answer_points:
        point.status = "supported"
        evidence = _source_evidence(card.card_id, point.point_id, point.text,
                                    card.technical_version)
        if not any(item.evidence_id == evidence.evidence_id for item in point.evidence):
            point.evidence.append(evidence)
        refs.append(evidence.evidence_id)
    card.evidence_refs = refs


def parse_qa_lines(lines: list[PdfLine], file_name: str,
                   profile: ParseProfile = DEFAULT_PROFILE) -> ParsedDocument:
    cards = []
    skipped = 0
    section: str | None = None
    question_parts: list[str] = []
    question_start = question_end = 0
    question_page = 0
    answer_lines: list[str] = []

    def flush() -> None:
        nonlocal question_parts, answer_lines, skipped
        if not question_parts:
            return
        question = _join_question(question_parts)
        answer = "\n".join(answer_lines).strip()
        # Remove common page furniture and repeated blank lines.
        answer = "\n".join(line for line in answer.splitlines()
                           if line.strip() and not PAGE_NOISE.match(line.strip()))
        answer = re.sub(r"\n{3,}", "\n\n", answer).strip()
        if (len(question) < 4 or len(answer) < 20 or question == answer
                or TOC_NOISE.search(question) or AD_NOISE.search(question)
                or JUNK_QUESTION.search(question)
                or AD_NOISE.search(answer[:80])):
            skipped += 1
        else:
            card = _card(file_name, section, question, answer,
                         question_start, question_end)
            if card.source_refs:
                card.source_refs[0].page = question_page or None
            card.processing_version = PROCESSING_VERSION
            card.verification_status = "DRAFT"
            if profile.verified_source:
                mark_source_verified(card)
            cards.append(card)
        question_parts = []
        answer_lines = []

    for line in lines:
        text = line.text
        if PAGE_NOISE.match(text):
            continue
        is_section = line.size >= profile.section_min
        is_question = profile.question_min <= line.size <= profile.question_max
        if is_section and not is_question:
            flush()
            if text not in SECTION_NOISE:
                section = text
            continue
        if is_question and not is_section:
            # Questions before the first real chapter title are TOC/front matter.
            if section is None:
                continue
            if question_parts and answer_lines:
                flush()
            if not question_parts:
                question_start, question_end, question_page = (
                    line.char_start, line.char_end, line.page)
            else:
                question_end = line.char_end
            question_parts.append(text)
            continue
        if question_parts:
            answer_lines.append(text)
    flush()
    return ParsedDocument(file_name, cards, skipped)


def parse_pdf_file(path: Path, profile: ParseProfile | None = None) -> ParsedDocument:
    profile = profile or PROFILES.get(path.name, DEFAULT_PROFILE)
    name = f"小林coding/{path.name}"
    return parse_qa_lines(extract_pdf_lines(path), name, profile)


def discover_documents(base: Path) -> tuple[list[ParsedDocument], list[str]]:
    """Return Q&A documents and a list of prose/duplicate files intentionally skipped."""
    summary = base / "小林八股面试题汇总"
    documents: list[ParsedDocument] = []
    skipped_files: list[str] = []
    for path in sorted(summary.glob("*.pdf")):
        if path.name in SKIP_FILES:
            skipped_files.append(f"{path.name}（重复版本）")
            continue
        documents.append(parse_pdf_file(path))
    # The four 图解 books are prose, not Q&A cards; retain them as source material
    # rather than fabricating question/answer boundaries with an LLM.
    for path in sorted(base.glob("*/*.pdf")):
        if path.parent.name.startswith("图解"):
            skipped_files.append(f"{path.name}（图解教程，非问答卡片）")
    return documents, skipped_files
