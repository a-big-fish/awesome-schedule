import pytest

from app.model.bagu_card import BaguCard, BaguSourceRef
from app.service.bagu_taxonomy import (
    detect_technology,
    detect_topic,
    repair_card_taxonomy,
    repair_legacy_taxonomy,
    section_tags,
)


@pytest.mark.parametrize(("question", "section", "expected"), [
    ("红黑树和 AVL 树有什么区别？", "数据结构与算法面试题", ("algorithm", "algorithm", "data_structure")),
    ("AVL树如何旋转？", None, ("algorithm", "algorithm", "data_structure")),
    ("Red-black tree 的约束有哪些？", None, ("algorithm", "algorithm", "data_structure")),
    ("B+树的查找过程是什么？", None, ("algorithm", "algorithm", "data_structure")),
    ("HashMap为什么会从链表改成红黑树？", "Java集合面试题", ("java", "java", "data_structure")),
    ("有序关联容器（基于红黑树实现）", None, ("language", "cpp", "data_structure")),
    ("C ++ 的 std::mutex 如何实现锁？", "C++面试题", ("language", "cpp", "concurrency")),
    ("shared_ptr的原理是什么？", None, ("language", "cpp", "memory_management")),
    ("C＋＋模板特化与实例化有什么区别？", None, ("language", "cpp", "templates")),
    ("std::vector迭代器何时失效？", None, ("language", "cpp", "standard_library")),
    ("Java泛型为什么用类型擦除？", None, ("java", "java", "generics")),
    ("Java中线程状态有哪些？", None, ("java", "java_concurrency", "thread_lifecycle")),
    ("Java Spring 的 Bean 生命周期是什么？", None, ("java", "spring", "bean")),
    ("MySQL 为什么用 B+ 树索引？", None, ("database", "mysql", "index")),
    ("B+树的特性是什么？", "MySQL面试题", ("database", "mysql", "index")),
    ("Redis 的 zset 为什么使用跳表？", None, ("database", "redis", "data_types")),
    ("Redis 的持久化", "MySQL篇", ("database", "redis", "persistence")),
])
def test_technology_and_topic_stay_independent(question, section, expected):
    domain, technology = detect_technology(question, section)
    topic, _ = detect_topic(question, technology)

    assert (domain, technology, topic) == expected


def test_section_accepts_fullwidth_cpp():
    assert section_tags("Ｃ＋＋面试题") == ("language", "cpp")


def test_source_only_legacy_card_projects_tags_without_mutating_content():
    original = BaguCard(
        card_id="legacy-tree",
        content_hash="existing-hash",
        question="红黑树和 AVL 树有什么区别？",
        original_question="红黑树和 AVL 树有什么区别？",
        domain="algorithm", technology="algorithm", topic="algorithm",
        technical_depth=4, difficulty="hard", reference_answer="示例答案",
        manual_edited=True, verification_status="VERIFIED",
        source_refs=[BaguSourceRef(file="sample.pdf", section="数据结构与算法面试题",
                                  char_start=0, char_end=1)],
    )

    assert repair_card_taxonomy(original) is original
    projected = repair_card_taxonomy(original, source_review_only=True)
    assert projected.model_dump(exclude={"topic"}) == original.model_dump(exclude={"topic"})
    assert original.topic == "algorithm"
    assert projected.topic == "data_structure"
    assert repair_card_taxonomy(projected, source_review_only=True) is projected


def test_legacy_reader_does_not_replace_specific_tags_or_subtopics():
    current = ("cpp", "cpp", "language_basics", "custom_lifetime")

    assert repair_legacy_taxonomy("shared_ptr的原理是什么？", *current) == current
    assert repair_legacy_taxonomy("AVL 树如何旋转？", "algorithm", "algorithm", "rotations", None) == (
        "algorithm", "algorithm", "rotations", None,
    )
