from io import BytesIO
from uuid import NAMESPACE_URL, uuid4, uuid5

from fastapi.testclient import TestClient
from PIL import Image

from app.core.dependencies import get_resume_file_storage
from app.mapper.s3_compatible_resume_file_storage import RustFSResumeFileStorage
from app.model.auth import AuthUser
from app.service.auth_service import hash_password
from tests.test_public_multiuser import _login, _public_fixture
from tests.test_s3_compatible_resume_file_storage import FakeS3Client


def test_calendar_note_image_is_private_and_sync_keeps_its_position(tmp_path):
    app, users, *_ = _public_fixture(tmp_path)
    bucket = FakeS3Client()
    storage = RustFSResumeFileStorage(client=bucket, ensure_bucket=False)
    app.dependency_overrides[get_resume_file_storage] = lambda: storage
    alice, bob = [AuthUser(email=f"{name}@example.test", password_hash=hash_password("test-password"),
                           email_verified=True) for name in ("alice", "bob")]
    users.create_user(alice)
    users.create_user(bob)

    data = BytesIO()
    Image.new("RGB", (32, 16), "blue").save(data, format="PNG")
    png = data.getvalue()
    upload_url = "/my-schedule/note-images"
    operation_id = uuid4()
    event_id = str(uuid5(NAMESPACE_URL, f"calendar:{alice.id}:{operation_id}"))

    with TestClient(app, base_url="https://testserver") as owner, TestClient(app, base_url="https://testserver") as other:
        content_type = {"Content-Type": "application/octet-stream"}
        assert owner.post(upload_url, headers=content_type, content=png).status_code == 401
        csrf = _login(owner, alice.email, "test-password")
        assert owner.post(upload_url, headers=content_type, content=png).status_code == 403
        headers = {"X-CSRF-Token": csrf, **content_type}
        assert owner.post(upload_url, headers=headers, content=b"<svg/>").status_code == 422
        assert owner.post(upload_url, headers=headers, content=b"x" * (8 * 1024 * 1024 + 1)).status_code == 413

        uploaded = owner.post(upload_url, headers=headers, content=png)
        assert uploaded.status_code == 201
        url = uploaded.json()["url"]
        assert owner.post(upload_url, headers=headers, content=png).json()["url"] == url
        key, = bucket.objects
        assert key.startswith("users/")
        assert "/schedule-notes/" in key
        assert bucket.objects[key] == (png, {"ContentType": "image/png"})

        assert other.get(url, follow_redirects=False).status_code == 303
        _login(other, bob.email, "test-password")
        assert other.get(url).status_code == 404
        served = owner.get(url)
        assert served.content == png
        assert served.headers["content-type"] == "image/png"
        assert served.headers["cache-control"] == "no-store"
        assert served.headers["x-content-type-options"] == "nosniff"

        note = f"图片前的备注![备注图片]({url})图片后的备注"
        result = owner.post(f"/my-schedule/calendar-sync/{operation_id}", headers={"X-CSRF-Token": csrf}, json={
            "action": "create", "event_id": event_id,
            "event": {"title": "带图片的日程", "type": "personal", "note": note,
                      "start_at": "2026-11-30T08:00:00+08:00", "end_at": "2026-11-30T09:00:00+08:00"},
        })
        assert result.status_code == 200
        assert result.json()["event"]["note"] == note
        detail = owner.get(f"/my-schedule/events/{event_id}")
        edit = owner.get(f"/my-schedule/events/{event_id}/edit")
        assert note in detail.text and note in edit.text
