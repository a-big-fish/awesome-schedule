"""Standard 八股 card parsing, storage, dedupe and verification tests."""

import json

import pytest

from app.mapper.memory_bagu_card_mapper import MemoryBaguCardMapper
from app.model.bagu_card import BaguAnswerPoint, BaguCard, BaguEvidence
from app.service.bagu_parser import _answer_points, parse_all, parse_docx_text
from app.service.bagu_service import BaguCardService
from app.service.bagu_taxonomy import (
    detect_technology,
    difficulty_for_depth,
    estimate_depth,
    standardize_question,
)
from app.service.bagu_verifier import BaguVerifier, FileEvidenceCollector


@pytest.fixture
def sample_documents(tmp_path):
    docx = (
        "MySQL篇\n"
        "问1：说一下 MySQL 的索引实现\n"
        "答：数据库索引通常通过额外的数据结构缩小查询扫描范围。"
        "有序的叶子节点可帮助处理区间查询并保留索引键顺序。\n"
    )
    question = "面向对象的核心概念是什么？"
    answer = (
        "封装把状态和有关操作放在一起，并通过稳定接口限制外部访问。"
        "多态让调用者使用公共接口处理不同实现，具体行为由实例决定。"
        "继承可复用已经定义的行为，组合也能将功能交给独立对象。"
        "这些方法有助于把变化留在各自模块中，同时保持调用接口稳定。"
    )
    path = tmp_path / "bagu.json"
    path.write_text(json.dumps({"entries": [
        {"name": "sample.docx", "text": docx},
        {"name": "second-source.docx", "text": docx},
        {"name": "sample.pdf", "text": f"Java篇\n{question}\nJava篇\n{question}\n{answer}\n"},
    ]}, ensure_ascii=False), encoding="utf-8")
    return parse_all(path)


def test_docx_parser_extracts_questions_answers_and_sections(sample_documents):
    documents = sample_documents
    docx = next(document for document in documents if document.name.endswith(".docx"))
    assert len(docx.cards) == 1
    first = docx.cards[0]
    assert first.technology == "mysql" and first.topic == "index"
    assert first.reference_answer
    assert len(first.answer_points) >= 2
    assert first.source_refs[0].section == "MySQL篇"
    assert first.verification_status == "DRAFT"
    assert first.technical_depth >= 2


def test_pdf_parser_uses_index_questions_and_detailed_answers(sample_documents):
    pdf = next(document for document in sample_documents if document.name.endswith(".pdf"))
    assert len(pdf.cards) == 1
    card = next(card for card in pdf.cards if "面向对象" in card.question)
    assert card.technology == "java"
    assert len(card.reference_answer) > 100
    assert card.verification_status == "DRAFT"


def test_long_answers_respect_point_limits():
    answer = "。".join([letter * 3605 for letter in "甲乙丙"] + ["丁" * 30])
    points = _answer_points(answer)

    assert len(points) == 8
    assert all(len(point.text) <= 1800 for point in points)
    assert sum(point.required for point in points) == 2


def test_taxonomy_keeps_difficulty_and_depth_separate():
    assert estimate_depth("说一下 MySQL 的索引实现") == 3
    assert estimate_depth("设计一个高并发订单系统") == 5
    assert estimate_depth("事务的隔离级别有哪些？") == 1
    assert difficulty_for_depth(1) == "easy"
    assert difficulty_for_depth(3) == "medium"
    assert difficulty_for_depth(5) == "hard"
    assert standardize_question("问17：说一下 TCP 的三次握手") == "TCP 的三次握手"
    assert detect_technology("Redis 的持久化", "MySQL篇") == ("database", "redis")


def test_card_ingest_is_idempotent_and_deduplicates_sources(sample_documents):
    service = BaguCardService(MemoryBaguCardMapper())
    first = service.ingest(sample_documents)
    second = service.ingest(sample_documents)
    assert first["inserted"] == 2
    assert first["duplicates"] == 1
    assert second["inserted"] == 0
    assert second["updated"] == 2
    assert second["duplicates"] == 3
    assert service.progress()["total"] == 2
    assert service.query(technology="mysql", limit=10)
    assert all(card.technology == "mysql" for card in service.query(technology="mysql", limit=10))


def test_manual_review_changes_status_and_records_history(sample_documents):
    service = BaguCardService(MemoryBaguCardMapper())
    service.ingest(sample_documents)
    card = service.query(limit=1)[0]
    reviewed = service.review(card.card_id, "REJECTED", "答案过时", actor="tester")
    assert reviewed.verification_status == "REJECTED"
    assert reviewed.manual_edited is True
    assert service.reviews(card.card_id)[0].reason == "答案过时"
    again = service.review(card.card_id, "DRAFT", "重新开放", actor="tester")
    assert again.verification_status == "DRAFT"


def test_postgres_mapper_is_read_only_and_queryable(postgres_settings):
    from app.mapper.postgres_bagu_card_mapper import PostgresBaguCardMapper

    mapper = PostgresBaguCardMapper(postgres_settings)
    cards = mapper.query(limit=1)
    assert all(card.content_hash for card in cards)
    progress = mapper.progress()
    assert progress["total"] >= 0


def _card(points: list[BaguAnswerPoint]) -> BaguCard:
    return BaguCard(
        card_id="card-1", question="MySQL 索引为什么使用 B+ 树？",
        original_question="MySQL 索引为什么使用 B+ 树？", domain="database", technology="mysql",
        topic="index", difficulty="hard", technical_depth=3, content_hash="hash-1",
        reference_answer="B+ 树矮胖、范围查询友好。", answer_points=points,
    )


class FakeCollector:
    def __init__(self, kind="official_docs", supports="supports"):
        self.kind = kind
        self.supports = supports

    def collect(self, card, point):
        return [BaguEvidence(evidence_id=f"e-{point.point_id}", point_id=point.point_id,
                             url="https://dev.mysql.com/doc/refman/8.0/en/innodb-indexes.html",
                             title="MySQL Indexes", snippet="B+ tree indexes",
                             source_type=self.kind, supports=self.supports)]


def test_verifier_requires_reliable_evidence_not_llm_confidence():
    card = _card([BaguAnswerPoint(point_id="p1", text="B+ 树范围查询更友好", required=True)])
    verified = BaguVerifier().verify(card, FakeCollector())
    assert verified.status == "VERIFIED"
    assert card.answer_points[0].status == "supported"

    draft = BaguVerifier().verify(_card([BaguAnswerPoint(point_id="p1", text="B+ 树范围查询更友好")]),
                                  FakeCollector(kind="community"))
    assert draft.status == "DRAFT"

    partial = BaguVerifier().verify(_card([BaguAnswerPoint(point_id="p1", text="B+ 树范围查询更友好")]),
                                    FakeCollector(supports="partial"))
    assert partial.status == "DRAFT"


def test_verifier_records_conflicts():
    card = _card([BaguAnswerPoint(point_id="p1", text="B+ 树范围查询更友好")])
    result = BaguVerifier().verify(card, FakeCollector(supports="contradicts"))
    assert result.status == "CONFLICTED"
    assert card.answer_points[0].status == "conflicted"


def test_file_evidence_collector_maps_point_evidence(tmp_path):
    path = tmp_path / "evidence.json"
    path.write_text(json.dumps({"cards": {"hash-1": {"p1": [{
        "evidence_id": "e1", "url": "https://dev.mysql.com/doc/refman/8.0/en/innodb-indexes.html",
        "title": "MySQL Indexes", "snippet": "B+ tree", "source_type": "official_docs",
        "supports": "supports",
    }]}}}), encoding="utf-8")
    collector = FileEvidenceCollector(path)
    card = _card([BaguAnswerPoint(point_id="p1", text="B+ 树")])
    assert BaguVerifier().verify(card, collector).status == "VERIFIED"


def test_http_search_collector_filters_to_official_domains(monkeypatch):
    import httpx
    from app.service.bagu_verifier import HttpSearchCollector

    class Response:
        def __init__(self, payload=None, text=""):
            self.payload, self.text = payload, text

        def raise_for_status(self):
            return None

        def json(self):
            return self.payload

    def fake_get(url, **kwargs):
        if url.endswith("/search"):
            return Response({"results": [
                {"url": "https://dev.mysql.com/doc/refman/8.0/en/innodb-indexes.html",
                 "title": "MySQL Indexes"},
                {"url": "https://example.com/blog", "title": "Blog"},
            ]})
        return Response(text="InnoDB indexes are B-tree data structures and support range queries.")

    monkeypatch.setattr(httpx, "get", fake_get)
    collector = HttpSearchCollector("https://search.example", max_queries=2)
    card = _card([BaguAnswerPoint(point_id="p1", text="B-tree indexes support range queries")])
    evidence = collector.collect(card, card.answer_points[0])
    assert len(evidence) == 1
    assert evidence[0].url.startswith("https://dev.mysql.com")
    assert evidence[0].source_type == "official_docs"


def test_parser_does_not_create_cards_without_a_question():
    assert parse_docx_text("empty.docx", "MySQL篇\n答：没有题目\n").cards == []
