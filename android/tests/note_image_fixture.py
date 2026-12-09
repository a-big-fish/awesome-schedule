"""Loopback-only Android acceptance fixture for private event note images."""

import argparse
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from struct import pack
from urllib.parse import parse_qs, urlsplit
from zlib import compress, crc32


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
COOKIE = "synthetic-note-image-session"
OWNER = "d5bc7ae6-c1bf-4928-b5f8-a2a546a845c1"
EVENT = "67573536-ad17-4937-b1dc-217fb898f8fe"


def snapshot():
    now = datetime.now(timezone(timedelta(hours=8)))
    start = now.replace(minute=0, second=0, microsecond=0)
    return {
        "schema_version": 1,
        "user_id": OWNER,
        "server_time": now.isoformat(),
        "events": [{
            "id": EVENT,
            "owner_id": OWNER,
            "title": "合成备注图片验收",
            "type": "personal",
            "start_at": start.isoformat(),
            "end_at": (start + timedelta(hours=1)).isoformat(),
            "timezone": "Asia/Shanghai",
            "note": f"图片前的合成文字\n![备注图片]({IMAGE_PATH})\n图片后的合成文字",
        }],
        "todos": [],
        "ideas": [],
        "experiences": [],
        "profile": {"workday_start": "00:00", "workday_end": "23:59"},
    }


class Handler(BaseHTTPRequestHandler):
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
            self.send(200, snapshot())
        elif path == "/api/mobile/v1/session":
            self.send(200, {"user_id": OWNER, "csrf_token": "local-session", "is_admin": False})
        elif path == IMAGE_PATH:
            print("Authenticated note image request", flush=True)
            if self.server.fail_first:
                self.server.fail_first = False
                self.send(503, {})
            else:
                self.send(200, IMAGE, mime="image/png")
        else:
            self.send(404, {})

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        path = urlsplit(self.path).path
        if path == "/auth/login":
            credentials = parse_qs(body.decode())
            if credentials.get("identifier") == ["fixture@example.com"] and credentials.get("password") == ["fixture-password"]:
                self.send(200, {"next": "/my-schedule"}, cookie=COOKIE)
            else:
                self.send(401, {"detail": "Synthetic account only"})
        elif path == "/auth/logout":
            self.send(200, {}, cookie="")
        elif path == "/my-schedule/telemetry" and self.authorized():
            self.send(200, {})
        else:
            self.send(404, {})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fail-first", action="store_true", help="return 503 on the first authenticated image request")
    arguments = parser.parse_args()
    with HTTPServer(("127.0.0.1", 8878), Handler) as server:
        server.fail_first = arguments.fail_first
        print("Android note image fixture on 127.0.0.1:8878", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
