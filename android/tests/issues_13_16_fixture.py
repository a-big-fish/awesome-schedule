"""Loopback-only synthetic backend for Android issues #13–#16 acceptance.

Serves the mobile API on one port (default 8878) and a mock personal ASR/GLM provider on
another (default 8879). Two synthetic accounts, one card deck, one event and every response are
generated locally; no real account, credential, audio or provider is contacted.

Run from the repository root:

    python android/tests/issues_13_16_fixture.py --api-port 8878 --asr-port 8879
    adb reverse tcp:8878 tcp:8878
    adb reverse tcp:8879 tcp:8879

Modes can be switched at runtime with ``POST /__control`` and inspected with ``GET /__state``
(loopback only), so one running fixture can drive multi-step cooldown, sync and note scenarios:

    asr: ok | empty | 503 | timeout | slow
    snapshot: ok | down
    calendar_sync: ok | reject | down
    bagu_sync: ok | ignore | fail
    session: ok | fail | slow   (fail: /session 503; slow: delay the next /session once by 6s)

Accepted synthetic sign-ins: fixture@example.com / synthetic-pass-123 (account A) and
fixture-b@example.com / synthetic-pass-456 (account B).
"""

import argparse
from datetime import datetime, timedelta, timezone
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import time
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

ZONE = timezone(timedelta(hours=8))
OWNER_A = "3f1d6a52-8f4e-4b57-9a11-2c6d0e5b7a90"
OWNER_B = "9c2f4e6a-1b3d-4f5a-8e7c-0d1e2f3a4b5c"
SESSION_A = "synthetic-session-a"
SESSION_B = "synthetic-session-b"
CSRF_A = "synthetic-csrf-a"
CSRF_B = "synthetic-csrf-b"
ACCOUNTS = {
    "fixture@example.com": {
        "owner": OWNER_A, "password": "synthetic-pass-123", "session": SESSION_A,
        "csrf": CSRF_A, "name": "合成用户A", "workday_start": "09:00", "workday_end": "18:00",
    },
    "fixture-b@example.com": {
        "owner": OWNER_B, "password": "synthetic-pass-456", "session": SESSION_B,
        "csrf": CSRF_B, "name": "合成用户B", "workday_start": "09:00", "workday_end": "18:00",
    },
}
SESSIONS = {account["session"]: (email, account) for email, account in ACCOUNTS.items()}

MODE_DEFAULT = {
    "asr": "ok",
    "snapshot": "ok",
    "calendar_sync": "ok",
    "bagu_sync": "ok",
    "session": "ok",
}


def now():
    return datetime.now(ZONE)


def event(event_id, title, kind, start, minutes, priority, **extra):
    record = {
        "id": event_id, "title": title, "type": kind, "priority": priority,
        "priority_scale": 20, "start_at": start.isoformat(),
        "end_at": (start + timedelta(minutes=minutes)).isoformat(),
        "timezone": "Asia/Shanghai", "all_day": False, "skip_weekends": False,
        "workday_only": False, "repeat_weekdays": [], "reminder_offsets_minutes": [],
        "reference_links": [], "note": None, "location_text": None, "position": None,
        "room_number": None, "meeting_url": None, "location_url": None,
        "completed_at": None, "cancelled_at": None,
        "created_at": start.isoformat(), "updated_at": start.isoformat(),
    }
    record.update(extra)
    return record


def initial_snapshot(account):
    today = now().replace(hour=0, minute=0, second=0, microsecond=0)
    tomorrow = today + timedelta(days=1)
    return {
        "schema_version": 1,
        "user_id": account["owner"],
        "server_time": now().isoformat(),
        "profile": {
            "user_id": account["owner"], "email": _email_for(account["owner"]),
            "display_name": account["name"], "workday_start": account["workday_start"],
            "workday_end": account["workday_end"],
        },
        "events": [
            event("synthetic-seed-event", "合成种子日程", "personal", tomorrow.replace(hour=10), 60, 10),
            event("synthetic-login-event", "合成登录后日程", "meeting", today.replace(hour=9), 30, 8),
        ],
        "todos": [{
            "id": "synthetic-todo", "title": "合成待办：检查队列",
            "due_date": today.date().isoformat(), "priority": 10, "completed_at": None,
        }],
        "ideas": [],
        "experiences": [],
        "outbox": [],
    }


def _email_for(owner):
    for email, account in ACCOUNTS.items():
        if account["owner"] == owner:
            return email
    return "fixture@example.com"


BAGU_CARDS = [
    {
        "card_id": "synthetic-bagu-mysql-index",
        "question": "MySQL InnoDB 为什么用 B+ 树而不是哈希索引？",
        "category": "fundamentals", "technology": "mysql", "topic": "index", "difficulty": "hard",
        "answer_points": [
            {"point_id": "p1", "text": "叶子页按主键顺序存放记录", "required": True,
             "status": "supported"},
            {"point_id": "p2", "text": "叶子页双向链表适合范围查询", "required": True,
             "status": "supported"},
        ],
        "reference_answer": "合成参考答案：B+ 树叶子页存数据并顺序连接，适合范围扫描。",
        "common_mistakes": ["说成 B 树叶子页存数据"], "follow_up_topics": ["覆盖索引", "回表"],
        "marked": False, "note": "",
    },
    {
        "card_id": "synthetic-bagu-redis-persist",
        "question": "Redis 的 RDB 和 AOF 应该怎么选？",
        "category": "fundamentals", "technology": "redis", "topic": "persistence", "difficulty": "medium",
        "answer_points": [
            {"point_id": "p1", "text": "RDB 是快照，恢复快", "required": True, "status": "supported"},
            {"point_id": "p2", "text": "AOF 记录写命令，丢数据少", "required": True, "status": "supported"},
        ],
        "reference_answer": "合成参考答案：允许少量丢失用 RDB，要求更稳时开 AOF。",
        "common_mistakes": ["以为 AOF 一定不丢数据"], "follow_up_topics": ["AOF 重写", "主从复制"],
        "marked": False, "note": "",
    },
]


class State:
    def __init__(self):
        self.lock = threading.Lock()
        self.modes = dict(MODE_DEFAULT)
        self.snapshots = {account["owner"]: initial_snapshot(account) for account in ACCOUNTS.values()}
        self.annotations = {account["owner"]: {} for account in ACCOUNTS.values()}
        self.favorites = {account["owner"]: {} for account in ACCOUNTS.values()}
        self.asr_requests = []
        self.calendar_requests = []
        self.bagu_requests = []
        self.interpret_requests = []
        self.provider_requests = []

    def reset(self):
        with self.lock:
            self.snapshots = {account["owner"]: initial_snapshot(account) for account in ACCOUNTS.values()}
            self.annotations = {account["owner"]: {} for account in ACCOUNTS.values()}
            self.favorites = {account["owner"]: {} for account in ACCOUNTS.values()}
            self.asr_requests = []
            self.calendar_requests = []
            self.bagu_requests = []
            self.interpret_requests = []
            self.provider_requests = []

    def summary(self):
        with self.lock:
            return {
                "modes": dict(self.modes),
                "counts": {
                    "asr": len(self.asr_requests),
                    "calendar_sync": len(self.calendar_requests),
                    "bagu_sync": len(self.bagu_requests),
                    "interpret": len(self.interpret_requests),
                    "provider": len(self.provider_requests),
                },
                "asr_requests": list(self.asr_requests),
                "calendar_sync_requests": list(self.calendar_requests),
                "bagu_sync_requests": list(self.bagu_requests),
                "interpret_requests": list(self.interpret_requests),
                "provider_requests": list(self.provider_requests),
                "favorites": {owner: dict(values) for owner, values in self.favorites.items()},
                "snapshot_owners": {owner: bool(snapshot) for owner, snapshot in self.snapshots.items()},
            }


STATE = State()


def parse_session(handler):
    cookies = SimpleCookie(handler.headers.get("Cookie", ""))
    session = cookies.get("schedule_session")
    if session is None or session.value not in SESSIONS:
        return None
    return SESSIONS[session.value]


class ApiHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        print("api", fmt % args, flush=True)

    def send(self, status, body, mime="application/json", cookie=None):
        payload = json.dumps(body).encode() if mime == "application/json" else body
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(payload)))
        if cookie is not None:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        try:
            self.wfile.write(payload)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def session(self):
        return parse_session(self)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/__state":
            self.send(200, STATE.summary())
            return
        if path == "/auth/form-config":
            self.send(200, {"csrf_token": "synthetic-form-csrf"})
            return
        if path.startswith("/android/"):
            self.send(404, {})
            return
        session = self.session()
        if session is None:
            self.send(401, {})
            return
        email, account = session
        owner = account["owner"]
        if path in {"/api/mobile/v1/snapshot", "/api/mobile/v1/calendar"}:
            if STATE.modes["snapshot"] == "down":
                self.send(503, {"detail": "合成：快照接口不可达"})
                return
            with STATE.lock:
                snapshot = json.loads(json.dumps(STATE.snapshots[owner]))
            snapshot["server_time"] = now().isoformat()
            snapshot["outbox"] = []
            self.send(200, snapshot)
        elif path == "/api/mobile/v1/session":
            mode = STATE.modes["session"]
            if mode == "fail":
                self.send(503, {"detail": "合成：会话校验不可用"})
                return
            if mode == "slow":
                with STATE.lock:
                    slow = STATE.modes["session"] == "slow"
                    if slow:
                        STATE.modes["session"] = "ok"
                if slow:
                    time.sleep(6.0)
            self.send(200, {"user_id": owner, "csrf_token": account["csrf"], "is_admin": False})
        elif path == "/api/mobile/v1/experiences":
            self.send(200, {"items": [], "total": 0, "page": 1, "pages": 1})
        elif path == "/api/mobile/v1/bagu/plaza":
            query = parse_qs(urlsplit(self.path).query)
            keyword = (query.get("q") or [""])[0].strip().lower()
            technology = (query.get("technology") or [""])[0].strip().lower()
            with STATE.lock:
                marks = STATE.annotations[owner]
                cards = []
                for card in BAGU_CARDS:
                    item = json.loads(json.dumps(card))
                    if item["card_id"] in marks:
                        item["marked"] = marks[item["card_id"]]["marked"]
                        item["note"] = marks[item["card_id"]]["note"]
                    if technology and item["technology"] != technology:
                        continue
                    if keyword and keyword not in item["question"].lower() \
                            and keyword not in item["reference_answer"].lower():
                        continue
                    cards.append(item)
            self.send(200, {"schema_version": 1, "cards": cards, "total": len(cards),
                            "marked_count": sum(1 for card in cards if card["marked"])})
        else:
            self.send(404, {})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b""
        path = urlsplit(self.path).path
        if path == "/__control":
            try:
                update = json.loads(raw or b"{}")
            except json.JSONDecodeError:
                self.send(400, {"detail": "invalid json"})
                return
            with STATE.lock:
                for key, value in update.items():
                    if key in MODE_DEFAULT:
                        STATE.modes[key] = str(value)
            self.send(200, STATE.summary())
            return
        if path == "/__reset":
            STATE.reset()
            self.send(200, STATE.summary())
            return
        if path == "/auth/login":
            form = parse_qs(raw.decode("utf-8", "replace"))
            email = (form.get("identifier") or [""])[0].strip().lower()
            password = (form.get("password") or [""])[0]
            account = ACCOUNTS.get(email)
            if account is None or account["password"] != password:
                self.send(401, {"detail": "Synthetic account only"})
                return
            self.send(200, {"next": "/my-schedule"},
                      cookie=f"schedule_session={account['session']}; Path=/; HttpOnly")
            return
        if path == "/auth/logout":
            self.send(200, {}, cookie="schedule_session=; Path=/; Max-Age=0; HttpOnly")
            return
        session = self.session()
        if session is None:
            self.send(401, {})
            return
        email, account = session
        owner = account["owner"]
        if path == "/my-schedule/telemetry":
            self.send(200, {})
            return
        if path == "/api/mobile/v1/events/interpret":
            payload = json.loads(raw or b"{}")
            text = str(payload.get("text", ""))
            with STATE.lock:
                STATE.interpret_requests.append({"text": text, "capture": self.headers.get("X-Awesome-Capture")})
            tomorrow = now().replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
            draft = {
                "title": "合成云端解析日程", "event_type": "personal",
                "start_at": tomorrow.replace(hour=9).isoformat(),
                "end_at": tomorrow.replace(hour=10).isoformat(),
                "timezone": "Asia/Shanghai", "all_day": False, "date_only": False,
                "workday_only": False, "skip_weekends": False, "repeat_weekdays": [],
                "reminder_offsets_minutes": [], "reference_links": [],
                "location_text": "", "position": "", "note": "合成解析备注：带项目复盘",
                "source_text": text, "assumptions": [], "warnings": [], "missing_fields": [],
            }
            self.send(200, {"schema_version": 1, "draft": draft, "engine": "rules"})
            return
        if "/calendar-sync/" in path:
            command = json.loads(raw or b"{}")
            command["operation_id"] = path.rsplit("/", 1)[-1]
            mode = STATE.modes["calendar_sync"]
            entry = {"action": command.get("action"), "operation_id": command["operation_id"],
                     "title": (command.get("event") or {}).get("title"),
                     "note": (command.get("event") or {}).get("note"),
                     "status": 200 if mode == "ok" else (422 if mode == "reject" else 503)}
            with STATE.lock:
                STATE.calendar_requests.append(entry)
            if mode == "down":
                self.send(503, {"detail": "合成：日程同步服务不可达"})
                return
            if mode == "reject":
                self.send(422, {"detail": "合成拒绝：用于验收失败状态"})
                return
            receipt = apply_calendar(owner, command)
            self.send(200, receipt)
            return
        if "/bagu/favorites/sync" in path:
            payload = json.loads(raw or b"{}")
            changes = payload.get("changes") or []
            mode = STATE.modes["bagu_sync"]
            with STATE.lock:
                STATE.bagu_requests.append({"changes": changes,
                                            "status": 200 if mode != "fail" else 503,
                                            "mode": mode})
                if mode != "fail":
                    for change in changes:
                        STATE.favorites[owner][change.get("card_id", "")] = bool(change.get("marked"))
            if mode == "fail":
                self.send(503, {"detail": "合成：收藏同步失败"})
                return
            if mode == "ignore":
                self.send(200, {"applied": [], "missing": []})
                return
            self.send(200, {"applied": [change.get("card_id") for change in changes], "missing": []})
            return
        if "/bagu/" in path and path.endswith("/annotation"):
            payload = json.loads(raw or b"{}")
            card_id = path.split("/bagu/", 1)[1].rsplit("/annotation", 1)[0]
            annotation = {"marked": bool(payload.get("marked")), "note": str(payload.get("note", "")),
                          "updated_at": now().isoformat()}
            with STATE.lock:
                STATE.annotations[owner][card_id] = annotation
            self.send(200, {"schema_version": 1, "annotation": annotation})
            return
        if "/bagu/" in path and path.endswith("/review"):
            payload = json.loads(raw or b"{}")
            self.send(200, {"schema_version": 1, "review_count": 1,
                            "next_review_at": (now() + timedelta(days=4)).isoformat(),
                            "ease": 2.5, "interval_days": 4})
            return
        self.send(404, {})


def apply_calendar(owner, command):
    action = command.get("action")
    event_id = str(command.get("event_id", ""))
    base = event_id.split("~", 1)[0]
    receipt = {"schema_version": 1, "user_id": owner, "operation_id": command.get("operation_id", ""),
               "server_time": now().isoformat()}
    with STATE.lock:
        events = STATE.snapshots[owner]["events"]
        record = next((item for item in events if item["id"] == base), None)
        if action in {"create", "edit"}:
            payload = command.get("event") or {}
            if record is None:
                record = event(base or str(uuid4()), payload.get("title", "合成日程"),
                               payload.get("type", "personal"), now(), 60, 10)
                events.append(record)
            for key, value in payload.items():
                record[key] = value
            record["updated_at"] = now().isoformat()
        elif action == "delete" and record is not None:
            events.remove(record)
            receipt["deleted_id"] = base
            return receipt
        elif action == "completion" and record is not None:
            record["completed_at"] = now().isoformat() if command.get("completed") else None
        elif action == "priority" and record is not None:
            record["priority"] = command.get("priority", record["priority"])
        receipt["event"] = record
    return receipt


class AsrHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        print("asr", fmt % args, flush=True)

    def send(self, status, body):
        payload = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        try:
            self.wfile.write(payload)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b""
        path = urlsplit(self.path).path
        if path == "/audio/transcriptions":
            mode = STATE.modes["asr"]
            with STATE.lock:
                STATE.asr_requests.append({"mode": mode, "bytes": len(raw),
                                           "auth_present": bool(self.headers.get("Authorization"))})
            if mode == "503":
                self.send(503, {"detail": "合成 ASR 503"})
            elif mode == "empty":
                self.send(200, {"text": ""})
            elif mode == "timeout":
                time.sleep(6.0)
                self.send(200, {"text": "明天上午九点讨论香蕉"})
            elif mode == "slow":
                time.sleep(1.0)
                self.send(200, {"text": "明天上午九点讨论香蕉"})
            else:
                self.send(200, {"text": "明天上午九点讨论香蕉"})
            return
        if path == "/chat/completions":
            # The acceptance build points any personal GLM request here so no external provider is
            # ever contacted. Returning 503 makes the client fall back to the shared synthetic parser.
            with STATE.lock:
                STATE.provider_requests.append({"path": path, "bytes": len(raw)})
            self.send(503, {"detail": "合成个人 GLM 不可用"})
            return
        self.send(404, {})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-port", type=int, default=8878)
    parser.add_argument("--asr-port", type=int, default=8879)
    args = parser.parse_args()
    api = ThreadingHTTPServer(("127.0.0.1", args.api_port), ApiHandler)
    asr = ThreadingHTTPServer(("127.0.0.1", args.asr_port), AsrHandler)
    threading.Thread(target=asr.serve_forever, daemon=True).start()
    print(f"issues 13-16 fixture: api=127.0.0.1:{args.api_port} asr=127.0.0.1:{args.asr_port}",
          flush=True)
    try:
        api.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        api.server_close()
        asr.server_close()


if __name__ == "__main__":
    main()
