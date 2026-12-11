"""Loopback-only Android acceptance fixture for the "My" page, event detail and drag gestures.

Unlike the note-image fixture this one also answers the calendar sync endpoints, so a
dragged timeline card can be verified end to end: optimistic outbox, POST, receipt and
the refreshed snapshot. Every record is synthetic.

Run it on a spare host port and point the device at it, for example:

    python android/tests/ui_refresh_fixture.py --port 8879
    adb reverse tcp:8878 tcp:8879
"""

import argparse
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from struct import pack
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


class Fixture:
    def __init__(self):
        self.state = initial_state()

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
        if path == "/auth/form-config":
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
        elif path == IMAGE_PATH:
            self.send(200, IMAGE, mime="image/png")
        else:
            self.send(404, {})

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
        elif "/calendar-sync/" in path:
            command = json.loads(body or b"{}")
            command["operation_id"] = path.rsplit("/", 1)[-1]
            print("calendar-sync", command.get("action"), command.get("event_id"), flush=True)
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8879)
    arguments = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", arguments.port), Handler) as server:
        print(f"Android UI refresh fixture on 127.0.0.1:{arguments.port}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
