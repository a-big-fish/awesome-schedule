"""Tests for importing the 小林coding Q&A PDF collection."""

from pathlib import Path

import pytest

from app.mapper.memory_bagu_card_mapper import MemoryBaguCardMapper
from app.model.bagu_card import BaguAnswerPoint, BaguCard, BaguSourceRef
from app.service.bagu_pdf_importer import parse_pdf_file
from app.service.bagu_parser import ParsedDocument
from app.service.bagu_service import BaguCardService

SOURCE = Path(
    r"C:\Users\people\Desktop\找工作找工作\小林coding图解网站合集PDF\小林八股面试题汇总"
    r"\100道+CPP面试题（基础+面向对象+STL+内存管理+新特性）-小林coding-v2.0.pdf"
)


@pytest.mark.skipif(not SOURCE.exists(), reason="local 小林coding source PDF is unavailable")
def test_lin_coding_pdf_extracts_questions_and_answers():
    document = parse_pdf_file(SOURCE)
    cards = document.cards
    assert len(cards) > 100
    assert all(card.verification_status in {"VERIFIED", "DRAFT"} for card in cards)
    card = next(card for card in cards if card.question)
    assert card.technology == "cpp"
    assert card.reference_answer
    assert not card.reference_answer.startswith(card.question)


def test_verified_card_is_not_overwritten_by_draft_source():
    mapper = MemoryBaguCardMapper()
    verified = BaguCard(
        card_id="verified", question="MySQL 索引为什么用 B+ 树？",
        original_question="MySQL 索引为什么用 B+ 树？", domain="database",
        technology="mysql", topic="index", technical_depth=3,
        reference_answer="短但已核验", content_hash="same-hash",
        answer_points=[BaguAnswerPoint(point_id="p1", text="已核验点", required=True)],
        verification_status="VERIFIED",
        source_refs=[BaguSourceRef(file="official", char_start=0, char_end=1)],
    )
    draft = verified.model_copy(update={
        "card_id": "draft", "reference_answer": "来自 PDF 的更长的未核验答案",
        "answer_points": [BaguAnswerPoint(point_id="p1", text="未核验点", required=True)],
        "verification_status": "DRAFT",
        "source_refs": [BaguSourceRef(file="lin", char_start=0, char_end=1)],
    })
    service = BaguCardService(mapper)
    service.ingest([ParsedDocument("official", [verified])])
    service.ingest([ParsedDocument("lin", [draft])])
    stored = mapper.get_by_hash("same-hash")
    assert stored.verification_status == "VERIFIED"
    assert stored.reference_answer == "短但已核验"
    assert {item.file for item in stored.source_refs} == {"official", "lin"}
