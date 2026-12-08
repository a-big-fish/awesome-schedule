"""Parse the staged 八股 documents into standard Q&A cards."""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from app.model.bagu_card import BaguAnswerPoint, BaguCard, BaguSourceRef
from app.service.bagu_taxonomy import (
    SECTION_TAGS,
    detect_technology,
    detect_topic,
    detect_version,
    difficulty_for_depth,
    estimate_depth,
    standardize_question,
)

BAGU_JSON = Path("data/bagu/bagu.json")
CARD_NAMESPACE = uuid.UUID("6b1f9d2e-0a9a-4f2e-8a7c-2f6c4e1b8d33")
PROCESSING_VERSION = "bagu-v1"
QUESTION_RE = re.compile(r"^\s*问\s*(\d+)\s*[：:]\s*(.+)$")
ANSWER_RE = re.compile(r"^\s*答\s*[：:]\s*(.+)$")
PAGE_NOISE = re.compile(r"^\s*(?:\d{1,4}|●|\u3000)\s*$")


@dataclass
class ParsedDocument:
    name: str
    cards: list[BaguCard]
    duplicates: int = 0


def _hash(technology: str, question: str) -> str:
    normalized = re.sub(r"[\s\u3000·•:：,，。.！!？?/\\|（）()\[\]【】\"'“”‘’\-_]+", "",
                        question.casefold())
    return hashlib.sha256(f"{technology}|{normalized}".encode("utf-8")).hexdigest()


def _answer_points(answer: str) -> list[BaguAnswerPoint]:
    normalized = re.sub(r"\s+", " ", answer)
    parts = re.split(r"[。；;]+", normalized)
    points = []
    seen = set()
    required_count = 0
    for part in parts:
        text = re.sub(r"^\s*(?:[-*●]|\d+[.、)])\s*", "", part).strip()
        if len(text) < 12 or text in seen:
            continue
        seen.add(text)
        required = required_count < 2 and len(text) >= 20
        if len(text) > 1800:
            for start in range(0, len(text), 1800):
                chunk = text[start:start + 1800]
                points.append(BaguAnswerPoint(
                    point_id=f"p{len(points) + 1}", text=chunk, required=required))
                required = False
                if len(points) >= 8:
                    break
            if required_count < 2 and required:
                required_count += 1
            continue
        if required:
            required_count += 1
        points.append(BaguAnswerPoint(point_id=f"p{len(points) + 1}", text=text,
                                     required=required))
        if len(points) >= 8:
            break
    return points


def _card(file: str, section: str | None, question: str, answer: str,
          char_start: int = 0, char_end: int = 0) -> BaguCard:
    original = question.strip()
    normalized = standardize_question(original)
    domain, technology = detect_technology(normalized, section)
    topic, subtopic = detect_topic(normalized, technology)
    depth = estimate_depth(normalized)
    points = _answer_points(answer) if answer.strip() else []
    content_hash = _hash(technology, normalized)
    return BaguCard(
        card_id=str(uuid.uuid5(CARD_NAMESPACE, content_hash)),
        question=normalized,
        original_question=original,
        domain=domain,
        technology=technology,
        topic=topic,
        subtopic=subtopic,
        difficulty=difficulty_for_depth(depth),
        technical_depth=depth,
        reference_answer=answer.strip(),
        answer_points=points,
        technical_version=detect_version(answer or normalized),
        source_refs=[BaguSourceRef(file=file, section=section, char_start=char_start,
                                   char_end=char_end)],
        verification_status="DRAFT" if answer.strip() else "RAW",
        processing_version=PROCESSING_VERSION,
        content_hash=content_hash,
    )


def parse_docx_text(name: str, text: str) -> ParsedDocument:
    cards: list[BaguCard] = []
    section = None
    question = ""
    answer: list[str] = []
    q_start = q_end = 0
    offset = 0

    def flush() -> None:
        nonlocal question, answer, q_start, q_end
        if question:
            cards.append(_card(name, section, question, "\n".join(answer), q_start, q_end))
        question = ""
        answer = []

    for raw in text.splitlines(keepends=True):
        line = raw.strip()
        line_start = offset
        offset += len(raw)
        if not line:
            continue
        heading = line.rstrip("：:")
        if heading in SECTION_TAGS:
            flush()
            section = heading
            continue
        matched = QUESTION_RE.match(line)
        if matched:
            flush()
            question = matched.group(2)
            q_start, q_end = line_start, line_start + len(raw)
            continue
        answer_match = ANSWER_RE.match(line)
        if answer_match and question:
            answer.append(answer_match.group(1))
            continue
        if question and not PAGE_NOISE.match(line):
            answer.append(line)
    flush()
    return ParsedDocument(name, cards)


def _looks_question(line: str) -> bool:
    text = line.strip()
    return len(text) >= 8 and (
        text.endswith(("？", "?")) or
        re.match(r"^(?:说一下|讲一下|讲一讲|说说|介绍一下|什么是|如何|为什么|怎么|你|"
                 r"谈谈|解释|比较|描述|列举|写一个|实现)", text) is not None
    )


def parse_pdf_text(name: str, text: str) -> ParsedDocument:
    lines = text.splitlines()
    offsets, cursor = [], 0
    for line in text.splitlines(keepends=True):
        offsets.append((cursor, line.strip()))
        cursor += len(line)

    headings = [(offsets[index][0], line.strip()) for index, line in enumerate(lines)
                if line.strip() in SECTION_TAGS]
    heading_index = {index: line.strip() for index, line in enumerate(lines)
                     if line.strip() in SECTION_TAGS}
    first_question = next((line.strip() for _, line in offsets
                           if _looks_question(line) and line.strip() not in SECTION_TAGS), "")
    if not first_question:
        return ParsedDocument(name, [])
    first_pos = text.find(first_question)
    qna_start = text.find(first_question, first_pos + len(first_question))
    if qna_start < 0:
        return ParsedDocument(name, [])

    index_questions: list[tuple[str, str | None]] = []
    seen = set()
    current_section = None
    for index, (_, line) in enumerate(offsets):
        if index in heading_index:
            current_section = heading_index[index]
            continue
        if _ < qna_start and len(line) >= 8 and line not in seen and not PAGE_NOISE.match(line) \
                and _looks_question(line):
            seen.add(line)
            index_questions.append((line, current_section))

    cards, skipped = [], 0
    positions = []
    for question, section in index_questions:
        position = text.find(question, qna_start)
        if position < 0:
            skipped += 1
            continue
        positions.append((position, question, section))
    positions.sort()
    for index, (position, question, section) in enumerate(positions):
        end = positions[index + 1][0] if index + 1 < len(positions) else min(len(text), position + 4000)
        answer = text[position + len(question):end]
        answer = "\n".join(line for line in answer.splitlines() if not PAGE_NOISE.match(line))
        answer = re.sub(r"\n{3,}", "\n\n", answer).strip()
        if len(answer) < 10:
            skipped += 1
            continue
        cards.append(_card(name, section, question, answer, position, end))
    return ParsedDocument(name, cards, skipped)


def _section_for(position: int, headings) -> str | None:
    current = None
    for heading_position, heading in headings:
        if heading_position < position:
            current = heading
        else:
            break
    return current


def load_entries(path: Path = BAGU_JSON) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8")).get("entries", [])


def parse_all(path: Path = BAGU_JSON) -> list[ParsedDocument]:
    documents = []
    for entry in load_entries(path):
        name = entry.get("name", "")
        text = entry.get("text", "")
        if name.lower().endswith(".docx"):
            documents.append(parse_docx_text(name, text))
        elif name.lower().endswith(".pdf"):
            documents.append(parse_pdf_text(name, text))
    return documents
