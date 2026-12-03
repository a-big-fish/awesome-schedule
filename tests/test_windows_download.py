import hashlib
import json

from fastapi.testclient import TestClient

from tests.test_public_multiuser import _public_fixture


def _client(tmp_path):
    app, *_ = _public_fixture(tmp_path)
    app.state.settings.windows_release_dir = str(tmp_path)
    return TestClient(app, base_url="https://testserver")


def test_downloads_are_public_and_installers_support_ranges(tmp_path):
    filename = "AwesomeSchedule-Windows-1.6.0-preview.32-x64-Setup.exe"
    payload = b"installer"
    (tmp_path / filename).write_bytes(payload)
    (tmp_path / "release.json").write_text(json.dumps({
        "version": "1.6.0-preview.32", "filename": filename,
        "sha256": hashlib.sha256(payload).hexdigest(), "notes": ["<script>untrusted</script>"],
    }), encoding="utf-8")
    with _client(tmp_path) as client:
        page = client.get("/download/windows")
        assert page.status_code == 200
        assert "1.6.0-preview.32" in page.text
        assert "下载安装程序" in page.text
        assert "从 GitHub 下载 ZIP" not in page.text
        assert "&lt;script&gt;untrusted&lt;/script&gt;" in page.text
        assert 'href="/download">下载客户端' in client.get("/my-schedule/experiences/plaza").text

        head = client.head("/download/windows/installer")
        assert head.status_code == 200
        assert head.content == b""
        assert filename in head.headers["content-disposition"]
        response = client.get("/download/windows/installer", headers={"Range": "bytes=1-3"})
        assert response.status_code == 206
        assert response.content == payload[1:4]


def test_github_zip_links_directly_to_release_asset(tmp_path):
    version = "1.6.0-preview.34"
    installer = f"AwesomeSchedule-Windows-{version}-x64-Setup.exe"
    zip_name = f"AwesomeSchedule-Windows-{version}-x64.zip"
    zip_sha256 = hashlib.sha256(b"zip installer").hexdigest()
    (tmp_path / installer).write_bytes(b"installer")
    (tmp_path / "release.json").write_text(json.dumps({
        "version": version, "filename": installer,
        "sha256": hashlib.sha256(b"installer").hexdigest(),
        "github_zip": {"tag": f"windows-v{version}", "filename": zip_name, "sha256": zip_sha256},
    }), encoding="utf-8")
    with _client(tmp_path) as client:
        page = client.get("/download/windows")
        assert page.status_code == 200
        assert 'href="/download/windows/installer"' in page.text
        assert f'href="https://github.com/a-big-fish/awesome-schedule/releases/download/windows-v{version}/{zip_name}"' in page.text
        assert zip_sha256 in page.text
        assert client.get(f"/download/windows/updates/{zip_name}").status_code == 404


def test_only_update_feed_and_packages_are_exposed(tmp_path):
    filenames = (
        "releases.win.json", "releases.win.json.sig",
        "AwesomeInterviewWindows-1.6.0-preview.31-full.nupkg",
        "AwesomeInterviewWindows-1.6.0-preview.32-delta.nupkg",
    )
    for filename in (*filenames, ".env", "release.json", "releases.linux.json"):
        (tmp_path / filename).write_bytes(b"fixture")
    with _client(tmp_path) as client:
        assert "还没有提供" in client.get("/download/windows").text
        assert client.head("/download/windows/installer").status_code == 404
        for filename in filenames:
            assert client.get(f"/download/windows/updates/{filename}").content == b"fixture"
        for filename in (".env", "release.json", "releases.linux.json", "missing.nupkg"):
            assert client.get(f"/download/windows/updates/{filename}").status_code == 404


SETUP = "AwesomeSchedule-Windows-1.6.0-preview.36-x64-Setup.exe"
CDN = "https://dl.example.test/win/" + SETUP
EXE_ASSET = "AwesomeSchedule-Windows-1.6.0-preview.36-x64.exe"
MIRROR = ("https://github.com/a-big-fish/awesome-schedule/releases/download/"
          "windows-v1.6.0-preview.36/" + EXE_ASSET)
ZIP_SHA = "b" * 64


def _write_manifest(tmp_path, **overrides):
    payload = {"version": "1.6.0-preview.36", "filename": SETUP,
               "sha256": "a" * 64, "notes": ["CDN 分发"]}
    payload.update(overrides)
    (tmp_path / "release.json").write_text(json.dumps(payload), encoding="utf-8")


def test_cdn_primary_and_github_mirror_need_no_local_installer(tmp_path):
    _write_manifest(tmp_path, size=104857600, url=CDN, github_file={
        "tag": "windows-v1.6.0-preview.36",
        "filename": EXE_ASSET,
        "sha256": ZIP_SHA,
    })
    with _client(tmp_path) as client:
        page = client.get("/download/windows")
        assert page.status_code == 200
        assert "100.0 MiB" in page.text
        assert f'href="{CDN}"' in page.text
        assert "CDN 下载由 Cloudflare R2 提供" in page.text
        assert f'href="{MIRROR}"' in page.text
        assert "从 GitHub 下载 EXE" in page.text and "需代理" in page.text
        assert "下载后直接运行安装程序" in page.text
        assert ZIP_SHA in page.text
        installer = client.get("/download/windows/installer", follow_redirects=False)
        assert installer.status_code == 302 and installer.headers["location"] == CDN
        head = client.head("/download/windows/installer", follow_redirects=False)
        assert head.status_code == 302
        assert client.get("/download/windows/local").status_code == 404


def test_msi_is_offered_with_its_own_checksum_and_the_exe_stays_available(tmp_path):
    name = "AwesomeSchedule-Windows-1.6.0-preview.36-x64.msi"
    msi_url = f"https://dl.example.test/win/{name}"
    msi_sha = "e" * 64
    _write_manifest(tmp_path, url=CDN, directory_installer={"filename": name, "url": msi_url, "sha256": msi_sha})
    with _client(tmp_path) as client:
        page = client.get("/download/windows")
        assert f'href="{msi_url}"' in page.text and "自选安装位置（MSI）" in page.text
        assert msi_sha in page.text
        assert "Change install folder" in page.text
        assert f'href="{CDN}"' in page.text
        assert client.head("/download/windows/installer", follow_redirects=False).headers["location"] == CDN


def test_signing_notice_is_rendered_until_the_installer_is_signed(tmp_path):
    _write_manifest(tmp_path, url=CDN, signing={"status": "pending"})
    with _client(tmp_path) as client:
        page = client.get("/download/windows")
        assert "关于代码签名" in page.text
        assert "尚未完成公开可信的代码签名" in page.text
        assert "github.com/a-big-fish/awesome-schedule" in page.text
    _write_manifest(tmp_path, url=CDN, signing={"status": "signed"})
    with _client(tmp_path) as client:
        assert "关于代码签名" not in client.get("/download/windows").text


def test_signing_notice_accepts_a_custom_explanation(tmp_path):
    _write_manifest(tmp_path, url=CDN, signing={"status": "unsigned", "note": "合成签名说明",
                                                "planned": "2026-12"})
    with _client(tmp_path) as client:
        page = client.get("/download/windows")
        assert "合成签名说明" in page.text and "2026-12" in page.text


def test_local_copy_is_offered_beside_the_cdn(tmp_path):
    payload = b"local installer"
    (tmp_path / SETUP).write_bytes(payload)
    _write_manifest(tmp_path, size=len(payload), url=CDN)
    with _client(tmp_path) as client:
        page = client.get("/download/windows")
        assert 'href="/download/windows/local"' in page.text and "本站直连下载" in page.text
        local = client.get("/download/windows/local")
        assert local.status_code == 200 and local.content == payload
        assert SETUP in local.headers["content-disposition"]
        assert client.get("/download/windows/installer", follow_redirects=False).status_code == 302


def test_invalid_external_addresses_are_ignored_without_hiding_the_release(tmp_path):
    payload = b"local installer"
    (tmp_path / SETUP).write_bytes(payload)
    _write_manifest(tmp_path, url="http://dl.example.test/win/insecure.exe")
    with _client(tmp_path) as client:
        page = client.get("/download/windows")
        assert page.status_code == 200
        assert "还没有提供" not in page.text
        assert 'href="/download/windows/installer"' in page.text
        assert "从 GitHub 下载 ZIP" not in page.text
        assert "CDN 下载" not in page.text
        installer = client.get("/download/windows/installer")
        assert installer.status_code == 200 and installer.content == payload
        assert "0.0 MiB" in page.text


def test_malformed_manifest_without_any_installer_still_reports_none(tmp_path):
    _write_manifest(tmp_path, url="http://dl.example.test/win/insecure.exe")
    with _client(tmp_path) as client:
        assert "还没有提供" in client.get("/download/windows").text
        assert client.get("/download/windows/installer", follow_redirects=False).status_code == 404

