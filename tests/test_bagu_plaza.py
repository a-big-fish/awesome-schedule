"""八股广场 service and route tests."""

from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.controller import bagu_plaza_controller
from app.core.dependencies import get_bagu_plaza_service
from app.mapper.memory_bagu_annotation_mapper import MemoryBaguAnnotationMapper
from app.mapper.memory_bagu_card_mapper import MemoryBaguCardMapper
from app.model.bagu_card import BaguAnswerPoint, BaguCard
from app.service.bagu_plaza_service import BaguPlazaService


def card(card_id, question, technology="mysql", topic="index", status="VERIFIED"):
    return BaguCard(
        card_id=card_id, question=question, original_question=question,
        domain="database", technology=technology, topic=topic, technical_depth=3,
        reference_answer=f"{question} 的参考答案", verification_status=status,
        content_hash=f"hash-{card_id}",
        answer_points=[BaguAnswerPoint(point_id="p1", text="答案点", required=True)],
    )


def service(owner="local"):
    cards = MemoryBaguCardMapper()
    cards.upsert(card("c1", "MySQL 索引为什么用 B+ 树？"))
    cards.upsert(card("c2", "Redis 持久化有哪些方式？", technology="redis",
                      topic="persistence", status="DRAFT"))
    return BaguPlazaService(cards, MemoryBaguAnnotationMapper(), owner)


def test_annotation_persists_and_marked_filter_isolated_by_owner():
    owner = service("owner-a")
    other = service("owner-b")
    owner.annotate("c1", marked=True, note="面试前重点复习")
    items, total, marked = owner.list_cards(marked_only=True)
    assert total == 1 and marked == 1
    assert items[0]["card"].card_id == "c1"
    assert items[0]["annotation"].note == "面试前重点复习"
    assert other.list_cards(marked_only=True)[1] == 0
    assert other.get("c1")[1] is None


def test_plaza_filters_and_detail():
    plaza = service()
    assert plaza.list_cards(technology="redis")[1] == 1
    assert plaza.list_cards(status="VERIFIED")[1] == 1
    assert plaza.list_cards(q="持久化")[1] == 1
    found = plaza.get("c1")
    assert found and found[0].question.startswith("MySQL")
    try:
        plaza.annotate("missing", marked=True)
    except LookupError:
        pass
    else:
        raise AssertionError("missing card must not be annotated")


def test_http_plaza_and_annotation_form():
    plaza = service()
    app = FastAPI()
    app.state.settings = SimpleNamespace(app_mode="local", performance_enabled=False)
    app.include_router(bagu_plaza_controller.router)
    app.dependency_overrides[get_bagu_plaza_service] = lambda: plaza
    client = TestClient(app)

    page = client.get("/my-schedule/bagu/plaza")
    assert page.status_code == 200
    assert "八股广场" in page.text
    assert "MySQL 索引为什么用 B+ 树？" in page.text

    detail = client.get("/my-schedule/bagu/plaza/c1")
    assert detail.status_code == 200
    assert "重点标注" in detail.text

    response = client.post("/my-schedule/bagu/c1/annotation",
                           data={"marked": "1", "note": "重点", "next": "/my-schedule/bagu/plaza/c1"},
                           follow_redirects=False)
    assert response.status_code == 303
    assert plaza.get("c1")[1].marked is True
    assert plaza.get("c1")[1].note == "重点"

    marked = client.get("/my-schedule/bagu/plaza?marked=1")
    assert "已标重点" in marked.text
    path = "/my-schedule/bagu/c1/annotation"
    for flag in ("0", "1"):
        assert client.post(path, data={"marked": flag}, follow_redirects=False).status_code == 303
        annotation = plaza.get("c1")[1]
        assert annotation.marked == (flag == "1")
        assert annotation.note == "重点"
    client.post(path, data={"marked": "1", "note": ""})
    assert plaza.get("c1")[1].note == ""

    # Empty query-string values from the browser form must not become a 422.
    filtered = client.get("/my-schedule/bagu/plaza?status=VERIFIED&depth=&technology=&topic=")
    assert filtered.status_code == 200

    batch = client.get("/my-schedule/bagu/plaza?batch=1")
    assert batch.status_code == 200
    assert "html" in batch.json()
    assert "data-bagu-id" in batch.json()["html"]


def test_bagu_plaza_uses_incremental_loading_and_auto_filters():
    from pathlib import Path

    template = Path("app/templates/bagu_plaza.html").read_text(encoding="utf-8")
    script = Path("app/static/js/bagu_plaza.js").read_text(encoding="utf-8")
    assert "data-bagu-filter-form" in template
    assert "data-bagu-clear" in template
    assert "data-bagu-next-page" in template
    assert "data-bagu-reveal-size" in template
    assert "batch=1" not in script or "params.set('batch', '1')" in script
    assert "requestSubmit" in script
    assert "revealNext" in script
    assert "loadNext" in script


def test_bagu_plaza_has_study_mode_and_answer_reveal_controls():
    from pathlib import Path

    template = Path("app/templates/bagu_plaza.html").read_text(encoding="utf-8")
    detail = Path("app/templates/bagu_plaza_detail.html").read_text(encoding="utf-8")
    script = Path("app/static/js/bagu_plaza.js").read_text(encoding="utf-8")
    assert "data-bagu-mode=\"quiz\"" in template
    assert "data-bagu-mode=\"recite\"" in template
    assert "bagu_plaza.js" in template and "bagu_plaza.js" in detail
    assert "data-bagu-reveal" in detail
    assert "data-bagu-answer" in detail
    assert "setAnswer" in script
    assert "filter: blur" in Path("app/static/css/interview-experience-plaza.css").read_text(encoding="utf-8")


def test_rejected_duplicate_cards_are_hidden_by_default():
    plaza = service()
    rejected = card("c3", "重复题", technology="mysql", topic="index", status="REJECTED")
    plaza.cards.upsert(rejected)
    items, total, _ = plaza.list_cards()
    assert all(row["card"].card_id != "c3" for row in items)
    assert total == 2
