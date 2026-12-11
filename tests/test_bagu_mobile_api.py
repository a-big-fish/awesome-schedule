"""Native 八股 plaza JSON API: list, detail, annotation and review scheduling."""

from datetime import datetime

from fastapi.testclient import TestClient

from app.core.dependencies import (get_bagu_annotation_mapper, get_bagu_card_mapper,
                                   get_bagu_review_mapper)
from app.mapper.memory_bagu_annotation_mapper import MemoryBaguAnnotationMapper
from app.mapper.memory_bagu_card_mapper import MemoryBaguCardMapper
from app.mapper.memory_bagu_review_mapper import MemoryBaguReviewMapper
from app.model.auth import AuthUser
from app.model.bagu_card import BaguAnswerPoint, BaguCard
from app.service.auth_service import hash_password
from test_public_multiuser import _login, _public_fixture


def _card(card_id, question, technology="mysql", topic="index", status="VERIFIED"):
    return BaguCard(
        card_id=card_id, question=question, original_question=question,
        domain="database", technology=technology, topic=topic, technical_depth=3,
        reference_answer=f"{question} 的参考答案", verification_status=status,
        content_hash=f"hash-{card_id}",
        answer_points=[BaguAnswerPoint(point_id="p1", text="答案点", required=True)],
        common_mistakes=["只背结论"], follow_up_topics=["B+ 树与 B 树的区别"],
    )


def _bagu_fixture(tmp_path):
    """Public app with synthetic cards and in-memory bagu stores."""
    app, users, *_ = _public_fixture(tmp_path)
    cards = MemoryBaguCardMapper()
    cards.upsert(_card("c1", "MySQL 索引为什么用 B+ 树？"))
    cards.upsert(_card("c2", "Redis 持久化有哪些方式？", technology="redis",
                       topic="persistence", status="DRAFT"))
    cards.upsert(_card("c3", "MySQL 事务隔离级别有哪些？", topic="transaction"))
    annotations = MemoryBaguAnnotationMapper()
    reviews = MemoryBaguReviewMapper()
    app.dependency_overrides[get_bagu_card_mapper] = lambda: cards
    app.dependency_overrides[get_bagu_annotation_mapper] = lambda: annotations
    app.dependency_overrides[get_bagu_review_mapper] = lambda: reviews
    return app, users, cards, annotations, reviews


def _user(users, label):
    user = AuthUser(email=f"{label}@example.com", password_hash=hash_password("bagu-test-password"),
                    email_verified=True)
    users.create_user(user)
    return user


def _session(client, user):
    _login(client, user.email, "bagu-test-password")
    return {"X-CSRF-Token": client.get("/api/mobile/v1/session").json()["csrf_token"]}


def test_bagu_plaza_list_filters_and_pages(tmp_path):
    app, users, *_ = _bagu_fixture(tmp_path)
    user = _user(users, "bagu-list")
    with TestClient(app, base_url="https://testserver") as client:
        _session(client, user)
        page = client.get("/api/mobile/v1/bagu/plaza")
        assert page.status_code == 200, page.text
        body = page.json()
        assert body["schema_version"] == 1
        assert body["total"] == 3 and body["marked_count"] == 0
        all_ids = [card["card_id"] for card in body["cards"]]
        assert sorted(all_ids) == ["c1", "c2", "c3"]
        card = body["cards"][0]
        for field in ("card_id", "question", "category", "technology", "topic", "difficulty",
                      "answer_points", "reference_answer", "common_mistakes",
                      "follow_up_topics", "marked", "note"):
            assert field in card
        assert card["answer_points"][0]["text"] == "答案点"
        assert card["marked"] is False and card["note"] == ""

        assert client.get("/api/mobile/v1/bagu/plaza", params={"q": "持久化"}).json()["total"] == 1
        assert client.get("/api/mobile/v1/bagu/plaza",
                          params={"technology": "mysql"}).json()["total"] == 2
        assert client.get("/api/mobile/v1/bagu/plaza",
                          params={"topic": "transaction"}).json()["total"] == 1
        assert client.get("/api/mobile/v1/bagu/plaza",
                          params={"q": "未知关键字"}).json()["cards"] == []

        first = client.get("/api/mobile/v1/bagu/plaza", params={"limit": 2, "offset": 0}).json()
        second = client.get("/api/mobile/v1/bagu/plaza", params={"limit": 2, "offset": 2}).json()
        assert [card["card_id"] for card in first["cards"]] == all_ids[:2]
        assert [card["card_id"] for card in second["cards"]] == all_ids[2:]
        assert first["total"] == second["total"] == 3
        odd = client.get("/api/mobile/v1/bagu/plaza", params={"limit": 2, "offset": 1}).json()
        assert [card["card_id"] for card in odd["cards"]] == all_ids[1:3]


def test_bagu_detail_and_annotation_are_owner_scoped(tmp_path):
    app, users, *_ = _bagu_fixture(tmp_path)
    writer = _user(users, "bagu-writer")
    reader = _user(users, "bagu-reader")
    with TestClient(app, base_url="https://testserver") as client:
        headers = _session(client, writer)
        detail = client.get("/api/mobile/v1/bagu/plaza/c1")
        assert detail.status_code == 200, detail.text
        card = detail.json()["card"]
        assert card["card_id"] == "c1" and card["annotation"]["marked"] is False

        saved = client.post("/api/mobile/v1/bagu/c1/annotation",
                            json={"marked": True, "note": "面试前重点复习"}, headers=headers)
        assert saved.status_code == 200, saved.text
        assert saved.json()["annotation"]["marked"] is True
        assert saved.json()["annotation"]["note"] == "面试前重点复习"
        assert saved.json()["annotation"]["updated_at"]

        marked = client.get("/api/mobile/v1/bagu/plaza").json()
        assert marked["marked_count"] == 1
        marked_card = next(card for card in marked["cards"] if card["card_id"] == "c1")
        assert marked_card["marked"] is True
        assert marked_card["note"] == "面试前重点复习"
        assert client.get("/api/mobile/v1/bagu/plaza/c1").json()["card"]["annotation"]["note"] == "面试前重点复习"

        assert client.post("/api/mobile/v1/bagu/c1/annotation",
                           json={"marked": False, "note": ""}, headers=headers).json()[
                               "annotation"]["marked"] is False
        assert client.get("/api/mobile/v1/bagu/plaza").json()["marked_count"] == 0

        client.cookies.clear()
        _session(client, reader)
        assert client.get("/api/mobile/v1/bagu/plaza").json()["marked_count"] == 0
        assert client.get("/api/mobile/v1/bagu/plaza/c1").json()["card"]["annotation"]["marked"] is False


def test_bagu_review_schedule_follows_ebbinghaus_steps(tmp_path):
    app, users, *_ = _bagu_fixture(tmp_path)
    user = _user(users, "bagu-review")
    other = _user(users, "bagu-review-other")
    with TestClient(app, base_url="https://testserver") as client:
        headers = _session(client, user)
        url = "/api/mobile/v1/bagu/c1/review"

        good = client.post(url, json={"rating": "good"}, headers=headers)
        assert good.status_code == 200, good.text
        first = good.json()
        assert first["review_count"] == 1
        assert first["interval_days"] == 3
        assert first["ease"] == 2.5
        assert datetime.fromisoformat(first["next_review_at"]) > datetime.now().astimezone()

        again = client.post(url, json={"rating": "again"}, headers=headers).json()
        assert again["review_count"] == 2
        assert again["interval_days"] == 1
        assert again["ease"] == 2.3

        good_again = client.post(url, json={"rating": "good"}, headers=headers).json()
        assert good_again["review_count"] == 3
        assert good_again["interval_days"] == 3

        easy = client.post(url, json={"rating": "easy"}, headers=headers).json()
        assert easy["review_count"] == 4
        assert easy["interval_days"] > good_again["interval_days"]
        assert easy["ease"] == 2.3

        hard = client.post(url, json={"rating": "hard"}, headers=headers).json()
        assert hard["review_count"] == 5
        assert hard["interval_days"] > easy["interval_days"]

        assert client.post(url, json={"rating": "unknown"}, headers=headers).status_code == 422

        client.cookies.clear()
        other_headers = _session(client, other)
        assert client.post(url, json={"rating": "good"}, headers=other_headers).json()["review_count"] == 1


def test_bagu_api_requires_login_and_reports_missing_cards(tmp_path):
    app, users, *_ = _bagu_fixture(tmp_path)
    user = _user(users, "bagu-missing")
    with TestClient(app, base_url="https://testserver") as client:
        assert client.get("/api/mobile/v1/bagu/plaza").status_code == 401
        assert client.get("/api/mobile/v1/bagu/plaza/c1").status_code == 401
        assert client.post("/api/mobile/v1/bagu/c1/annotation",
                           json={"marked": True, "note": ""}).status_code == 401
        assert client.post("/api/mobile/v1/bagu/c1/review", json={"rating": "good"}).status_code == 401

        headers = _session(client, user)
        assert client.get("/api/mobile/v1/bagu/plaza/missing").status_code == 404
        assert client.post("/api/mobile/v1/bagu/missing/annotation",
                           json={"marked": True, "note": ""}, headers=headers).status_code == 404
        assert client.post("/api/mobile/v1/bagu/missing/review",
                           json={"rating": "good"}, headers=headers).status_code == 404
