import httpx
from fastapi.testclient import TestClient

from app.service import android_release_service
from tests.test_public_multiuser import _public_fixture


def test_public_android_download_reads_and_validates_the_channel(tmp_path, monkeypatch):
    app, *_ = _public_fixture(tmp_path)
    now = 0.0
    requests = []
    feed = "https://cfr2.hunaochufang.xyz/android/latest-arm64-v8a.json"
    filename = "AwesomeSchedule-Android-1312-arm64-v8a-aaaaaaaaaaaaaaaa.apk"
    release = {
        "schema_version": 1, "package_name": "xyz.hunaochufang.awesomeinterview", "abi": "arm64-v8a",
        "version_code": 1312, "version_name": "1.4.0-alpha5.1312", "filename": filename,
        "size": 81_149_011, "min_sdk": 26, "sha256": "a" * 64,
        "signer_sha256": android_release_service._DEBUG_SIGNER_SHA256,
    }

    def response(request):
        requests.append(str(request.url))
        return httpx.Response(200, json=release)

    with httpx.Client(transport=httpx.MockTransport(response)) as upstream:
        monkeypatch.setattr(android_release_service.httpx, "stream", upstream.stream)
        monkeypatch.setattr(android_release_service, "monotonic", lambda: now)
        with TestClient(app, base_url="https://testserver") as client:
            entry = client.get("/download", follow_redirects=False)
            assert (entry.status_code, entry.headers["location"]) == (302, "/download/windows")
            windows = client.get("/download/windows")
            assert 'href="/download/windows" aria-current="page"' in windows.text
            assert 'href="/download/android"' in windows.text
            assert not requests

            android = client.get("/download/android")
            assert android.status_code == 200
            assert 'href="/download/android" aria-current="page"' in android.text
            assert "1.4.0-alpha5.1312" in android.text
            assert "77.4 MiB" in android.text and "Android 8.0" in android.text
            assert "a" * 64 in android.text
            assert android.text.index("关于 APK 签名") < android.text.index("下载 APK")
            assert "当前预览版使用 Android 调试证书签名" in android.text
            assert "签名证书 SHA-256 指纹" in android.text and release["signer_sha256"] in android.text
            assert f'href="https://cfr2.hunaochufang.xyz/android/{filename}"' in android.text
            assert client.get("/download/android").text == android.text
            assert requests == [feed]

            now = 121.0
            release["filename"] = "../../wrong.apk"
            assert filename in client.get("/download/android").text
            assert requests == [feed, feed]

            now = 24 * 60 * 60 + 1.0
            unavailable = client.get("/download/android").text
            assert "暂时无法获取" in unavailable
            assert "wrong.apk" not in unavailable and "下载 APK" not in unavailable
            assert "关于 APK 签名" not in unavailable

            now += 16.0
            release["filename"] = filename
            del release["signer_sha256"]
            legacy = client.get("/download/android").text
            assert "关于 APK 签名" in legacy and "下载 APK" in legacy
            assert "调试证书签名" not in legacy and "签名证书 SHA-256 指纹" not in legacy
