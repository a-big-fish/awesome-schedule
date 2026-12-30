"""Loopback-only Android acceptance fixture for the "My" page, event detail and drag gestures.

Unlike the note-image fixture this one also answers the calendar sync endpoints, so a
dragged timeline card can be verified end to end: optimistic outbox, POST, receipt and
the refreshed snapshot. It also serves the 八股广场 endpoints so memory cards, marking
and the review round trip can be checked on a device. Every record is synthetic.

Run it on a spare host port and point the device at it, for example:

    python android/tests/ui_refresh_fixture.py --port 8879
    adb reverse tcp:8878 tcp:8879

``--bagu empty`` makes the plaza return no cards (the client then falls back to its
bundled sample card in debug builds) and ``--bagu error`` makes it fail so the retry
state can be checked.

``--stats normal|zero|empty|error`` serves the daily statistics dashboard contract
(``GET /api/mobile/v1/stats/daily``); ``--stats-delay`` delays that endpoint so the
loading state can be captured, and ``/__control?stats=...`` switches the mode without
restarting the fixture.

``--overlap`` makes the first create/edit calendar-sync request return 409 with a
synthetic conflict title; the client's automatic ``confirm_overlap=true`` retry then
saves normally. ``/__control?overlap=1|0`` switches it at runtime.
"""

import argparse
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from struct import pack
import time
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4
from zlib import compress, crc32

ZONE = timezone(timedelta(hours=8))
COOKIE = "synthetic-ui-refresh-session"
OWNER = "3f1d6a52-8f4e-4b57-9a11-2c6d0e5b7a90"
CSRF = "synthetic-ui-refresh-csrf"


def png_chunk(kind, data):
    return pack(">I", len(data)) + kind + data + pack(">I", crc32(kind + data))


def sample_image():
    width, height = 240, 110
    blue, teal, amber = bytes((29, 87, 152)), bytes((1, 142, 126)), bytes((224, 128, 24))
    row = b"\x00" + blue * 80 + teal * 80 + amber * 80
    return (
        b"\x89PNG\r\n\x1a\n"
        + png_chunk(b"IHDR", pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + png_chunk(b"IDAT", compress(row * height))
        + png_chunk(b"IEND", b"")
    )


IMAGE = sample_image()
IMAGE_PATH = f"/my-schedule/note-images/{sha256(IMAGE).hexdigest()}.png"


def event(event_id, title, kind, start, minutes, priority, **extra):
    record = {
        "id": event_id,
        "owner_id": OWNER,
        "title": title,
        "type": kind,
        "priority": priority,
        "priority_scale": 20,
        "start_at": start.isoformat(),
        "end_at": (start + timedelta(minutes=minutes)).isoformat(),
        "timezone": "Asia/Shanghai",
        "all_day": False,
        "skip_weekends": False,
        "workday_only": False,
        "repeat_weekdays": [],
        "reminder_offsets_minutes": [],
        "reference_links": [],
        "note": None,
        "location_text": None,
        "position": None,
        "room_number": None,
        "meeting_url": None,
        "location_url": None,
        "completed_at": None,
        "cancelled_at": None,
        "created_at": start.isoformat(),
        "updated_at": start.isoformat(),
    }
    record.update(extra)
    return record


def bagu_card(card_id, question, technology, topic, difficulty, points, reference, mistakes, follow_ups):
    """One synthetic 八股 card in the shape the mobile plaza API returns."""
    return {
        "card_id": card_id,
        "question": question,
        "category": "fundamentals",
        "technology": technology,
        "topic": topic,
        "difficulty": difficulty,
        "answer_points": [
            {"point_id": f"{card_id}-p{number}", "text": text, "required": required,
             "status": "supported"}
            for number, (text, required) in enumerate(points, start=1)
        ],
        "reference_answer": reference,
        "common_mistakes": mistakes,
        "follow_up_topics": follow_ups,
        "marked": False,
        "note": "",
    }


BAGU_CARDS = [
    bagu_card(
        "synthetic-bagu-mysql-index",
        "MySQL InnoDB 为什么用 B+ 树而不是哈希索引？",
        "mysql",
        "index",
        "hard",
        [
            ("InnoDB 的索引是 B-tree 结构，叶子页按主键顺序存放记录", True),
            ("叶子页之间用双向链表相连，适合范围查询和排序", True),
            ("哈希索引只能等值查询，不支持范围扫描", False),
        ],
        "合成参考答案：B+ 树把数据都放在叶子页，非叶子页只存键，树更矮，范围查询可以顺序读叶子链表。",
        ["说成 B 树叶子页存数据", "忽略回表成本"],
        ["覆盖索引", "最左前缀", "回表"],
    ),
    bagu_card(
        "synthetic-bagu-redis-persist",
        "Redis 的 RDB 和 AOF 应该怎么选？",
        "redis",
        "persistence",
        "medium",
        [
            ("RDB 是快照，文件小、恢复快，但可能丢最后一次快照之后的数据", True),
            ("AOF 记录写命令，丢数据少，但文件更大、恢复更慢", True),
        ],
        "合成参考答案：允许丢少量数据时用 RDB，要求更稳时开 AOF 并配合 rewrite；生产上常见两者同时开启。",
        ["以为 AOF 一定不丢数据", "忘记 fsync 策略影响"],
        ["AOF 重写", "主从复制"],
    ),
]

BAGU_MODE = "cards"
STATS_MODE = "normal"
STATS_DELAY = 0.0
OVERLAP_MODE = False


def stats_payload(mode):
    """Synthetic 30-day daily statistics in the mobile stats contract shape."""
    today = datetime.now(ZONE).date()
    days = []
    for offset in range(29, -1, -1):
        day = today - timedelta(days=offset)
        index = 29 - offset
        if mode == "zero":
            completed = unfinished = expired = created = 0
        else:
            completed = (index * 3 + 2) % 6
            unfinished = (index * 2 + 1) % 3
            expired = 1 if index % 7 == 0 else 0
            created = (index + 1) % 4
        days.append({"date": day.isoformat(), "completed": completed, "unfinished": unfinished,
                     "expired": expired, "created": created})
    totals = {key: sum(day[key] for day in days)
              for key in ("completed", "unfinished", "expired", "created")}
    return {
        "timezone": "Asia/Shanghai",
        "range": {"days": 30, "start": days[0]["date"], "end": days[-1]["date"]},
        "days": days,
        "totals": totals,
    }


def initial_state():
    today = datetime.now(ZONE).replace(hour=0, minute=0, second=0, microsecond=0)
    return {
        "schema_version": 1,
        "user_id": OWNER,
        "server_time": datetime.now(ZONE).isoformat(),
        "profile": {
            "user_id": OWNER,
            "email": "fixture@example.com",
            "display_name": "合成用户",
            "workday_start": "08:00",
            "workday_end": "18:00",
        },
        "events": [
            event("synthetic-standup", "合成晨会", "meeting", today.replace(hour=9), 30, 8),
            event("synthetic-interview", "合成面试 · 后端二面", "interview", today.replace(hour=11), 60, 14,
                  position="后端开发", note="合成备注：准备项目复盘。"),
            event("synthetic-note-image", "合成备注图片验收", "personal", today.replace(hour=14), 60, 10,
                  note="图片前的合成文字\n![备注图片](" + IMAGE_PATH + ")\n图片后的合成文字\n"
                       + "\n".join(f"合成备注第 {index} 行：用于检查详情页滚动时顶部操作是否固定。"
                                   for index in range(1, 9))),
            event("synthetic-review", "合成周会", "meeting", today.replace(hour=16, minute=30), 30, 6),
            event("synthetic-training", "合成全天培训", "course", today, 1440, 12, all_day=True),
        ],
        "todos": [{
            "id": "synthetic-todo", "title": "合成待办：更新简历", "due_date": today.date().isoformat(),
            "priority": 10, "completed_at": None,
        }],
        "ideas": [
            {"id": "synthetic-idea-1", "title": "合成想法：整理面经", "status": "pending",
             "arranged_event_id": None},
            {"id": "synthetic-idea-2", "title": "合成想法：投递简历", "status": "pending",
             "arranged_event_id": None},
        ],
        "experiences": [],
        "outbox": [],
    }


def add_many_tasks(state):
    """Add a dense synthetic morning for the portrait day-view acceptance."""
    today = datetime.now(ZONE).replace(hour=9, minute=0, second=0, microsecond=0)
    for index in range(1, 13):
        state["events"].append(event(
            f"synthetic-many-{index:02d}", f"合成多任务 {index:02d}", "personal",
            today, 60, 10 + index % 5,
        ))


class Fixture:
    def __init__(self):
        self.state = initial_state()
        self.bagu_annotations = {}
        self.bagu_reviews = {}

    def bagu_cards(self):
        """Synthetic cards with the annotations applied so far."""
        cards = []
        for card in BAGU_CARDS:
            item = json.loads(json.dumps(card))
            annotation = self.bagu_annotations.get(item["card_id"])
            if annotation is not None:
                item["marked"] = annotation["marked"]
                item["note"] = annotation["note"]
            cards.append(item)
        return cards

    def annotate(self, card_id, marked, note):
        annotation = {"marked": marked, "note": note, "updated_at": datetime.now(ZONE).isoformat()}
        self.bagu_annotations[card_id] = annotation
        return annotation

    def review(self, card_id, rating):
        count = self.bagu_reviews.get(card_id, 0) + 1
        self.bagu_reviews[card_id] = count
        interval = {"again": 1, "hard": 2, "good": 4, "easy": 7}.get(rating, 4)
        return {
            "schema_version": 1,
            "review_count": count,
            "next_review_at": (datetime.now(ZONE) + timedelta(days=interval)).isoformat(),
            "ease": 2.5,
            "interval_days": interval,
        }

    def apply(self, command):
        """Apply one sync command to the synthetic state and return the receipt."""
        action = command.get("action")
        event_id = command.get("event_id", "")
        base = str(event_id).split("~", 1)[0]
        record = next((item for item in self.state["events"] if item["id"] == base), None)
        receipt = {"schema_version": 1, "user_id": OWNER, "operation_id": command.get("operation_id", ""),
                   "server_time": datetime.now(ZONE).isoformat()}
        if action in {"create", "edit"}:
            payload = command.get("event") or {}
            if record is None:
                record = event(base, payload.get("title", "合成日程"), payload.get("type", "personal"),
                               datetime.now(ZONE), 60, 10)
                self.state["events"].append(record)
            for key, value in payload.items():
                record[key] = value
            record["updated_at"] = datetime.now(ZONE).isoformat()
        elif action == "priority" and record is not None:
            record["priority"] = command.get("priority", record["priority"])
            record["updated_at"] = datetime.now(ZONE).isoformat()
        elif action == "completion" and record is not None:
            record["completed_at"] = datetime.now(ZONE).isoformat() if command.get("completed") else None
        elif action == "delete" and record is not None:
            self.state["events"].remove(record)
            receipt["deleted_id"] = base
            return receipt
        receipt["event"] = record
        return receipt


FIXTURE = Fixture()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def send(self, status, body, mime="application/json", cookie=None):
        payload = json.dumps(body).encode() if mime == "application/json" else body
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(payload)))
        if cookie is not None:
            self.send_header("Set-Cookie", f"schedule_session={cookie}; Path=/; HttpOnly")
        self.end_headers()
        self.wfile.write(payload)

    def authorized(self):
        cookies = SimpleCookie(self.headers.get("Cookie", ""))
        session = cookies.get("schedule_session")
        return session is not None and session.value == COOKIE

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/__control":
            self.control()
        elif path == "/auth/form-config":
            self.send(200, {"csrf_token": "local-form"})
        elif path.startswith("/android/"):
            self.send(404, {})
        elif not self.authorized():
            self.send(401, {})
        elif path in {"/api/mobile/v1/snapshot", "/api/mobile/v1/calendar"}:
            self.send(200, FIXTURE.state)
        elif path == "/api/mobile/v1/session":
            self.send(200, {"user_id": OWNER, "csrf_token": CSRF, "is_admin": False})
        elif path == "/api/mobile/v1/experiences":
            self.send(200, {"items": [], "total": 0, "page": 1, "pages": 1})
        elif path == "/api/mobile/v1/bagu/plaza":
            self.send_bagu_plaza()
        elif path == "/api/mobile/v1/stats/daily":
            self.send_stats()
        elif path == IMAGE_PATH:
            self.send(200, IMAGE, mime="image/png")
        else:
            self.send(404, {})

    def control(self):
        """Switch synthetic modes without restarting the fixture (acceptance only)."""
        global STATS_MODE, BAGU_MODE, OVERLAP_MODE
        query = parse_qs(urlsplit(self.path).query)
        if "stats" in query and query["stats"][0] in {"normal", "empty", "zero", "error"}:
            STATS_MODE = query["stats"][0]
        if "bagu" in query and query["bagu"][0] in {"cards", "empty", "error"}:
            BAGU_MODE = query["bagu"][0]
        if "overlap" in query and query["overlap"][0] in {"0", "1"}:
            OVERLAP_MODE = query["overlap"][0] == "1"
        self.send(200, {"stats": STATS_MODE, "bagu": BAGU_MODE, "overlap": OVERLAP_MODE})

    def send_stats(self):
        if STATS_DELAY:
            time.sleep(STATS_DELAY)
        if STATS_MODE == "error":
            self.send(503, {"detail": "合成错误：用于验收统计失败重试"})
            return
        if STATS_MODE == "empty":
            today = datetime.now(ZONE).date()
            self.send(200, {
                "timezone": "Asia/Shanghai",
                "range": {"days": 30, "start": (today - timedelta(days=29)).isoformat(),
                          "end": today.isoformat()},
                "days": [],
                "totals": {"completed": 0, "unfinished": 0, "expired": 0, "created": 0},
            })
            return
        self.send(200, stats_payload(STATS_MODE))

    def send_bagu_plaza(self):
        if BAGU_MODE == "error":
            self.send(503, {"detail": "合成错误：用于验收失败重试"})
            return
        if BAGU_MODE == "empty":
            self.send(200, {"schema_version": 1, "cards": [], "total": 0, "marked_count": 0})
            return
        query = parse_qs(urlsplit(self.path).query)
        keyword = (query.get("q") or [""])[0].strip().lower()
        technology = (query.get("technology") or [""])[0].strip().lower()
        cards = [
            card for card in FIXTURE.bagu_cards()
            if (not technology or card["technology"] == technology)
            and (not keyword or keyword in card["question"].lower()
                 or keyword in card["reference_answer"].lower())
        ]
        self.send(200, {"schema_version": 1, "cards": cards, "total": len(cards),
                        "marked_count": sum(1 for card in cards if card["marked"])})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length) if length else b""
        path = urlsplit(self.path).path
        if path == "/auth/login":
            credentials = parse_qs(body.decode())
            if credentials.get("identifier") == ["fixture@example.com"]:
                self.send(200, {"next": "/my-schedule"}, cookie=COOKIE)
            else:
                self.send(401, {"detail": "Synthetic account only"})
        elif path == "/auth/logout":
            self.send(200, {}, cookie="")
        elif path == "/my-schedule/telemetry" and self.authorized():
            self.send(200, {})
        elif not self.authorized():
            self.send(401, {})
        elif "/bagu/" in path and path.endswith("/annotation"):
            payload = json.loads(body or b"{}")
            card_id = path.split("/bagu/", 1)[1].rsplit("/annotation", 1)[0]
            annotation = FIXTURE.annotate(card_id, bool(payload.get("marked")),
                                          str(payload.get("note", "")))
            self.send(200, {"schema_version": 1, "annotation": annotation})
        elif "/bagu/" in path and path.endswith("/review"):
            payload = json.loads(body or b"{}")
            card_id = path.split("/bagu/", 1)[1].rsplit("/review", 1)[0]
            self.send(200, FIXTURE.review(card_id, str(payload.get("rating", "good"))))
        elif "/calendar-sync/" in path:
            command = json.loads(body or b"{}")
            command["operation_id"] = path.rsplit("/", 1)[-1]
            action = command.get("action")
            confirmed = bool(command.get("confirm_overlap"))
            if OVERLAP_MODE and action in {"create", "edit"} and not confirmed:
                print("calendar-sync overlap 409", action, command.get("event_id"), flush=True)
                self.send(409, {"detail": "日程时间有重叠", "conflicts": ["合成晨会"]})
            else:
                print("calendar-sync", action, command.get("event_id"), "confirmed=" + str(confirmed), flush=True)
                self.send(200, FIXTURE.apply(command))
        elif "/todo-sync/" in path:
            command = json.loads(body or b"{}")
            todo = next((item for item in FIXTURE.state["todos"]
                         if item["id"] == command.get("todo_id")), None)
            if command.get("action") == "completion" and todo is not None:
                todo["completed_at"] = datetime.now(ZONE).isoformat() if command.get("completed") else None
            self.send(200, {"schema_version": 1, "user_id": OWNER,
                            "operation_id": path.rsplit("/", 1)[-1], "todo": todo})
        elif "/idea-sync/" in path:
            command = json.loads(body or b"{}")
            idea = next((item for item in FIXTURE.state["ideas"]
                         if item["id"] == command.get("idea_id")), None)
            self.send(200, {"schema_version": 1, "user_id": OWNER,
                            "operation_id": path.rsplit("/", 1)[-1], "idea": idea})
        else:
            self.send(404, {})


def main():
    global BAGU_MODE, STATS_MODE, STATS_DELAY, OVERLAP_MODE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8879)
    parser.add_argument("--bagu", choices=("cards", "empty", "error"), default="cards",
                        help="八股广场数据：cards 正常返回、empty 返回空列表、error 返回 503")
    parser.add_argument("--stats", choices=("normal", "empty", "zero", "error"), default="normal",
                        help="统计看板数据：normal 正常、empty 空列表、zero 全 0、error 返回 503")
    parser.add_argument("--stats-delay", type=float, default=0.0,
                        help="统计接口延迟秒数，用于截取加载中状态")
    parser.add_argument("--overlap", action="store_true",
                        help="首次 create/edit 返回 409 冲突，confirm_overlap=true 后保存")
    parser.add_argument("--many", action="store_true",
                        help="追加 12 条同一时段的合成任务，用于竖屏日视图多任务验收")
    arguments = parser.parse_args()
    BAGU_MODE = arguments.bagu
    STATS_MODE = arguments.stats
    STATS_DELAY = arguments.stats_delay
    OVERLAP_MODE = arguments.overlap
    if arguments.many:
        add_many_tasks(FIXTURE.state)
    with ThreadingHTTPServer(("127.0.0.1", arguments.port), Handler) as server:
        print(f"Android UI refresh fixture on 127.0.0.1:{arguments.port} "
              f"(bagu={BAGU_MODE}, stats={STATS_MODE})",
              flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
