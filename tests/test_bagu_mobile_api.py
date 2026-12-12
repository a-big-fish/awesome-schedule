"""Native 八股 plaza JSON API: list, detail, annotation and review scheduling."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql
from psycopg.rows import dict_row

from fastapi.testclient import TestClient

from app.core.dependencies import (get_bagu_annotation_mapper, get_bagu_card_mapper,
                                   get_bagu_review_mapper)
from app.mapper.memory_bagu_annotation_mapper import MemoryBaguAnnotationMapper
from app.mapper.memory_bagu_card_mapper import MemoryBaguCardMapper
from app.mapper.memory_bagu_review_mapper import MemoryBaguReviewMapper
from app.model.auth import AuthUser
from app.model.bagu_annotation import BaguAnnotation
from app.model.bagu_review_state import BaguReviewState
from app.service.bagu_plaza_service import BaguPlazaService
from app.model.bagu_card import BaguAnswerPoint, BaguCard, BaguReviewRecord, BaguSourceRef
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


def _legacy_cards(cards):
    tree = _card("tree", "红黑树和 AVL 树有什么区别？", "algorithm", "algorithm")
    tree.manual_edited = True
    cards.upsert(tree)
    cards.add_review(BaguReviewRecord(
        review_id="source-tree", card_id="tree", from_status="DRAFT", to_status="VERIFIED",
        actor="user_provided_source",
    ))
    cpp = _card("cpp", "shared_ptr的原理是什么？", "cpp", "language_basics")
    cards.upsert(cpp)
    mysql_tree = _card("mysql-tree", "B+树的特点有哪些？")
    mysql_tree.source_refs = [
        BaguSourceRef(file="synthetic", section="旧目录", char_start=0, char_end=1),
        BaguSourceRef(file="synthetic", section="MySQL篇", char_start=0, char_end=1),
    ]
    cards.upsert(mysql_tree)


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
        item = client.get("/api/mobile/v1/bagu/plaza", params={
            "include_review": True, "q": "B+ 树",
        }).json()["cards"][0]
        assert item["review"] == {key: value for key, value in first.items() if key != "schema_version"}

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


def test_bagu_due_reviews_filter_before_pagination_and_remain_private(tmp_path, monkeypatch):
    now = datetime(2026, 12, 12, 4, 30, tzinfo=timezone.utc)
    monkeypatch.setattr("app.service.bagu_review_service._now", lambda: now)
    app, users, cards, annotations, reviews = _bagu_fixture(tmp_path)
    user = _user(users, "bagu-due")
    other = _user(users, "bagu-due-other")
    for index in range(4, 8):
        cards.upsert(_card(f"c{index}", f"MySQL 合成题 {index}"))

    overdue = BaguReviewState(
        card_id="c1", user_id=user.id, review_count=2, ease=2.3456,
        interval_days=1, next_review_at=now - timedelta(days=7),
    )
    reviews.save(overdue)
    reviews.save(BaguReviewState(card_id="c3", user_id=user.id, review_count=1, next_review_at=now))
    reviews.save(BaguReviewState(
        card_id="c4", user_id=user.id, review_count=1, next_review_at=now + timedelta(seconds=1),
    ))
    reviews.save(BaguReviewState(
        card_id="c5", user_id=user.id, review_count=0, next_review_at=now - timedelta(days=1),
    ))
    reviews.save(BaguReviewState(card_id="c6", user_id=user.id, review_count=1))
    reviews.save(BaguReviewState(card_id="c7", user_id=other.id, review_count=1, next_review_at=now))
    for card_id in ("c3", "c4"):
        annotations.save(BaguAnnotation(owner_id=user.id, card_id=card_id, marked=True))

    owners_read = []
    list_for_user = reviews.list_for_user

    def recorded_list(owner_id):
        owners_read.append(owner_id)
        return list_for_user(owner_id)

    monkeypatch.setattr(reviews, "list_for_user", recorded_list)
    url = "/api/mobile/v1/bagu/plaza"
    with TestClient(app, base_url="https://testserver") as client:
        assert client.get(url, params={"review_due": True}).status_code == 401
        _session(client, user)

        legacy = client.get(url, params={"seed": 7}).json()
        assert legacy["total"] == 7
        assert all("review" not in card for card in legacy["cards"])
        assert owners_read == []

        with_review = client.get(url, params={"seed": 7, "include_review": True})
        assert with_review.headers["Cache-Control"] == "no-store"
        states = {card["card_id"]: card["review"] for card in with_review.json()["cards"]}
        assert owners_read == [user.id]
        assert states["c1"] == {"review_count": 2, "next_review_at": overdue.next_review_at.isoformat(),
                                "interval_days": 1, "ease": 2.346}
        assert states["c2"] is None  # New card.
        assert states["c4"]["next_review_at"] == (now + timedelta(seconds=1)).isoformat()
        assert states["c5"] is None  # Zero reviews, even if a date was recorded.
        assert states["c6"]["next_review_at"] is None  # No due date.
        assert states["c7"] is None  # Only the other account reviewed it.

        params = {"seed": 7, "review_due": True, "technology": "mysql", "q": "MySQL"}
        expected_order = [card["card_id"] for card in legacy["cards"] if card["card_id"] in {"c1", "c3"}]
        for offset, expected in enumerate(expected_order):
            page = client.get(url, params={**params, "limit": 1, "offset": offset}).json()
            assert page["total"] == 2 and page["has_more"] == (offset == 0)
            assert [card["card_id"] for card in page["cards"]] == [expected]
            assert page["cards"][0]["review"] == states[expected]
        assert client.get(url, params={**params, "q": "事务"}).json()["total"] == 1
        marked = client.get(url, params={**params, "marked_only": True}).json()
        assert [card["card_id"] for card in marked["cards"]] == ["c3"]
        assert marked["total"] == 1 and marked["marked_count"] == 2

        client.cookies.clear()
        _session(client, other)
        due_other = client.get(url, params={"review_due": True}).json()
        assert due_other["total"] == 1
        assert [card["card_id"] for card in due_other["cards"]] == ["c7"]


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


def test_seed_keeps_exact_offsets_and_filters_in_one_order(tmp_path):
    app, users, cards, *_ = _bagu_fixture(tmp_path)
    for index in range(20):
        technology = "mysql" if index % 2 else "redis"
        cards.upsert(_card(f"extra-{index}", f"合成八股问题 {index}", technology=technology))
    user = _user(users, "bagu-seeded")

    with TestClient(app, base_url="https://testserver") as client:
        _session(client, user)

        def query(**params):
            result = client.get("/api/mobile/v1/bagu/plaza", params=params)
            assert result.status_code == 200, result.text
            page = result.json()
            return [card["card_id"] for card in page["cards"]], page

        all_ids, body = query(seed=0, limit=50)
        assert not body["has_more"]
        assert len(all_ids) == len(set(all_ids)) == 23
        assert query(seed=1, limit=50)[0] != all_ids
        assert query(seed=0, limit=50)[0] == all_ids
        sliced, page = query(seed=0, limit=6, offset=7)
        assert sliced == all_ids[7:13]
        assert page["has_more"] and page["total"] == len(all_ids)
        filtered, _ = query(seed=0, technology="mysql", limit=50)
        assert filtered == [card_id for card_id in all_ids if cards.get(card_id).technology == "mysql"]
        assert query(seed=0, offset=99)[0] == []
        assert not query(seed=0, offset=99)[1]["has_more"]
        for invalid in (-1, 2147483648):
            assert client.get("/api/mobile/v1/bagu/plaza", params={"seed": invalid}).status_code == 422


def test_seeded_mobile_taxonomy_filters_projected_tags_before_paging(tmp_path):
    app, users, cards, *_ = _bagu_fixture(tmp_path)
    _legacy_cards(cards)
    user = _user(users, "bagu-taxonomy")
    route = "/api/mobile/v1/bagu/plaza"
    with TestClient(app, base_url="https://testserver") as client:
        _session(client, user)
        projected = client.get(route, params={
            "seed": 5, "technology": "algorithm", "topic": "data_structure",
        }).json()
        assert projected["total"] == 1
        assert [(row["card_id"], row["topic"]) for row in projected["cards"]] == [("tree", "data_structure")]
        assert projected["cards"][0]["reference_answer"] == cards.get("tree").reference_answer
        assert client.get(route, params={"seed": 5, "technology": "cpp", "topic": "memory_management"}).json()[
            "cards"][0]["card_id"] == "cpp"
        legacy = client.get(route, params={"technology": "algorithm", "topic": "algorithm"}).json()
        assert legacy["cards"][0]["topic"] == "algorithm"
        assert cards.get("tree").topic == "algorithm"


def test_batch_favorites_requires_csrf_preserves_note_and_replays_final_state(tmp_path):
    app, users, _, annotations, _ = _bagu_fixture(tmp_path)
    user = _user(users, "bagu-favorites")
    other = _user(users, "bagu-favorites-other")
    url = "/api/mobile/v1/bagu/favorites/sync"
    payload = {"changes": [{"card_id": "c1", "marked": False},
                           {"card_id": "missing", "marked": True},
                           {"card_id": "c2", "marked": True}]}
    annotations.save(BaguAnnotation(owner_id=user.id, card_id="c1", marked=True, note="保留 Web 笔记"))
    annotations.save(BaguAnnotation(owner_id=other.id, card_id="c1", marked=True, note="另一个账号的笔记"))

    with TestClient(app, base_url="https://testserver") as client:
        assert client.post(url, json=payload).status_code == 401
        headers = _session(client, user)
        assert client.post(url, json=payload).status_code == 403

        result = client.post(url, json=payload, headers=headers)
        assert result.status_code == 200, result.text
        assert result.json() == {"applied": ["c1", "c2"], "missing": ["missing"]}
        assert result.headers["Cache-Control"] == "no-store"
        before = annotations.get(user.id, "c1")
        assert not before.marked and before.note == "保留 Web 笔记"
        assert annotations.get(user.id, "c2").note == ""
        assert not annotations.get(user.id, "missing")
        assert client.post(url, json=payload, headers=headers).json() == result.json()
        assert annotations.get(user.id, "c1") == before
        assert annotations.get(other.id, "c1").note == "另一个账号的笔记"

        marked = client.get("/api/mobile/v1/bagu/plaza", params={"marked_only": True, "seed": 0}).json()
        assert [card["card_id"] for card in marked["cards"]] == ["c2"]
        assert marked["marked_count"] == marked["total"] == 1
        assert not marked["has_more"]

        invalid_inputs = [
            {"changes": [payload["changes"][0], payload["changes"][0]]},
            {"changes": [{"card_id": str(i), "marked": True} for i in range(51)]},
            {"changes": [{"card_id": "c1", "marked": "true"}]},
            {"changes": [{"card_id": "c1", "marked": True, "note": "无权覆盖"}]},
        ]
        for invalid in invalid_inputs:
            assert client.post(url, json=invalid, headers=headers).status_code == 422
        assert annotations.get(user.id, "c1") == before


def test_postgres_seed_and_favorites_match_memory_and_batch_rolls_back(postgres_settings):
    from app.mapper.postgres_bagu_annotation_mapper import PostgresBaguAnnotationMapper
    from app.mapper.postgres_bagu_card_mapper import PostgresBaguCardMapper

    from app.core.postgres import ensure_postgres_database

    settings = postgres_settings
    ensure_postgres_database(settings)
    schema = f"bagu_mobile_{uuid4().hex}"

    def connection():
        return psycopg.connect(settings.postgres_dsn, row_factory=dict_row,
                               options=f"-c search_path={schema}")

    with psycopg.connect(settings.postgres_dsn, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            cards = PostgresBaguCardMapper(connection_factory=connection)
            annotations = PostgresBaguAnnotationMapper(connection_factory=connection)
            memory = MemoryBaguCardMapper()
            for index in range(10):
                card = _card(f"c{index}", f"SQL 题目 {index}",
                             technology="mysql" if index % 2 else "redis")
                cards.upsert(card)
                memory.upsert(card)
            kwargs = {"technology": "mysql", "limit": 2, "offset": 1, "seed": 43}
            page, total = cards.search_page(**kwargs)
            expected, expected_total = memory.search_page(**kwargs)
            assert [card.card_id for card in page] == [card.card_id for card in expected]
            assert total == expected_total == 5
            assert cards.search_page(technology="mysql", offset=80, seed=43) == ([], 5)

            for store in (cards, memory):
                _legacy_cards(store)
                tree_page, tree_total = store.search_page(
                    technology="algorithm", topic="data_structure", seed=43,
                )
                assert tree_total == 1 and tree_page[0].card_id == "tree"
                cpp_page, _ = store.search_page(technology="cpp", topic="memory_management", seed=43)
                assert cpp_page[0].card_id == "cpp"
                sql_trees, _ = store.search_page(technology="mysql", topic="index", q="B+树", seed=43)
                assert sql_trees[0].card_id == "mysql-tree"

                store.add_review(BaguReviewRecord(
                    review_id="manual-tree", card_id="tree", from_status="VERIFIED",
                    to_status="VERIFIED", actor="synthetic-reviewer",
                ))
                assert store.search_page(topic="data_structure", seed=43) == ([], 0)
                assert store.search_page(technology="algorithm", topic="algorithm", seed=43)[1] == 1

            service = BaguPlazaService(cards, annotations, "owner")
            initial = annotations.save(BaguAnnotation(owner_id="owner", card_id="c1",
                                                       marked=False, note="原 Web 笔记"))
            with connection() as db:
                db.execute("ALTER TABLE bagu_annotations ADD CONSTRAINT reject_c2 CHECK (card_id <> 'c2')")
            with pytest.raises(psycopg.errors.CheckViolation):
                service.sync_favorites({"c1": True, "c2": True})
            assert annotations.get("owner", "c1") == initial
            assert annotations.get("owner", "c2") is None
            with connection() as db:
                db.execute("ALTER TABLE bagu_annotations DROP CONSTRAINT reject_c2")

            result = service.sync_favorites({"c1": True, "c2": True, "missing": False})
            assert result == {"applied": ["c1", "c2"], "missing": ["missing"]}
            saved = annotations.get("owner", "c1")
            assert saved.marked and saved.note == initial.note
            assert service.sync_favorites({"c1": True}) == {"applied": ["c1"], "missing": []}
            assert annotations.get("owner", "c1") == saved
            assert annotations.list_for_owner("other") == []
        finally:
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
