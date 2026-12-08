"""Deterministic parser tests for the 小林coding Q&A PDF staging pipeline."""

from app.model.bagu_card import BaguAnswerPoint, BaguCard
from app.service.bagu_pdf_importer import (
    PdfLine, mark_source_verified, parse_qa_lines,
)
from app.service.bagu_taxonomy import section_tags


def _line(text: str, size: float, page: int = 1) -> PdfLine:
    return PdfLine(page=page, text=text, size=size, char_start=0, char_end=len(text))


def test_parse_qa_lines_requires_section_and_joins_split_questions():
    lines = [
        _line("Java面试篇", 16.5),                 # TOC before a real section: skipped
        _line("MySQL面试题", 30.9),
        _line("MySQL 索引为什么使用 B+ 树？", 16.5, 2),
        _line("因为 B+ 树叶子节点有序，支持范围查询，且磁盘 IO 次数更少。", 10.3, 2),
        _line("联合索引的最左匹配原则是什么？", 16.5, 3),
        _line("它要求查询条件从索引最左列开始，否则后面的列无法使用索引。", 10.3, 3),
        _line("索引失效的常见场景有哪些？", 16.5, 5),
        _line("函数计算、隐式转换、前导模糊匹配等都会导致索引失效。", 10.3, 5),
    ]
    document = parse_qa_lines(lines, "lin_coding/test.pdf")
    assert len(document.cards) == 3
    first = document.cards[0]
    assert first.technology == "mysql"
    assert first.topic in {"index", "general"}
    assert first.source_refs[0].section == "MySQL面试题"
    assert first.source_refs[0].page == 2
    assert "B+ 树" in first.reference_answer
    assert first.verification_status == "DRAFT"


def test_parse_qa_lines_joins_a_question_split_across_lines():
    lines = [
        _line("MySQL面试题", 30.9),
        _line("联合索引(a,b,c)，查询条件 where b > xxx and a = x", 16.5),
        _line("会生效吗", 16.5),
        _line("索引会生效，a 和 b 字段都能利用联合索引。", 10.3),
    ]
    document = parse_qa_lines(lines, "lin_coding/test.pdf")
    assert len(document.cards) == 1
    assert document.cards[0].question.endswith("会生效吗")
    assert "索引会生效" in document.cards[0].reference_answer


def test_ad_and_toc_questions_are_skipped():
    lines = [
        _line("MySQL面试题", 30.9),
        _line("推荐学习", 16.5),
        _line("点击了解训练营，扫码加群。", 10.3),
        _line("MySQL 事务隔离级别有哪些？", 16.5),
        _line("读未提交、读已提交、可重复读、串行化，四种级别逐级增强隔离性。", 10.3),
    ]
    document = parse_qa_lines(lines, "lin_coding/test.pdf")
    assert len(document.cards) == 1
    assert "推荐学习" not in document.cards[0].question


def test_mark_source_verified_attaches_pdf_evidence_to_points():
    card = BaguCard(
        card_id="card-1", question="MySQL 索引是什么？",
        original_question="MySQL 索引是什么？", domain="database",
        technology="mysql", topic="index", technical_depth=2,
        reference_answer="索引是加速查询的数据结构。",
        answer_points=[BaguAnswerPoint(point_id="p1", text="索引是加速查询的数据结构")],
        verification_status="DRAFT", content_hash="hash",
    )
    mark_source_verified(card)
    assert card.answer_points[0].status == "supported"
    assert card.answer_points[0].evidence[0].source_type == "textbook"
    assert card.evidence_refs


def test_section_mapping_covers_new_pdf_sections():
    assert section_tags("MySQL面试题") == ("database", "mysql")
    assert section_tags("C++面试题") == ("language", "cpp")
    assert section_tags("Golang面试题") == ("language", "golang")
    assert section_tags("Linux 命令面试题") == ("tools", "linux")
    assert section_tags("Git 面试题") == ("tools", "git")
    assert section_tags("测试开发面试题") == ("testing", "testing")
