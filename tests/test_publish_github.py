"""GitHub publisher: naming, ZIP packing, manifest merge and dry-run."""

import importlib.util
import json
import zipfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "publish_github.py"
_spec = importlib.util.spec_from_file_location("publish_github", SCRIPT)
publish = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(publish)

VERSION = "1.6.0-preview.36"
SETUP = f"AwesomeSchedule-Windows-{VERSION}-x64-Setup.exe"
EXE = f"AwesomeSchedule-Windows-{VERSION}-x64.exe"
ZIP = f"AwesomeSchedule-Windows-{VERSION}-x64.zip"


def _staging(root: Path) -> dict:
    installer = root / SETUP
    installer.write_bytes(b"installer bytes")
    release = {"version": VERSION, "filename": SETUP, "sha256": publish.file_sha256(installer),
               "size": installer.stat().st_size, "notes": ["fixture"]}
    (root / "release.json").write_text(json.dumps(release), encoding="utf-8")
    return release


def test_tag_and_asset_names_follow_the_manifest_contract():
    assert publish.tag_for(VERSION) == f"windows-v{VERSION}"
    assert publish.exe_asset_name(VERSION) == EXE
    assert publish.zip_asset_name(VERSION) == ZIP


def test_build_zip_wraps_the_setup_exe_and_verification_readme(tmp_path):
    installer = tmp_path / SETUP
    installer.write_bytes(b"zip me")
    archive = publish.build_zip(installer, tmp_path / "out.zip", version=VERSION, sha256="a" * 64)
    with zipfile.ZipFile(archive) as opened:
        assert opened.namelist() == [SETUP, "README.txt"]
        assert opened.read(SETUP) == b"zip me"
        readme = opened.read("README.txt").decode("utf-8")
    assert VERSION in readme and "A" * 64 in readme
    assert "尚未完成公开可信的代码签名" in readme
    assert "https://github.com/a-big-fish/awesome-schedule" in readme


def test_build_zip_drops_the_warning_when_signed(tmp_path):
    installer = tmp_path / SETUP
    installer.write_bytes(b"zip me")
    archive = publish.build_zip(installer, tmp_path / "out.zip", version=VERSION, sha256="a" * 64, signed=True)
    with zipfile.ZipFile(archive) as opened:
        readme = opened.read("README.txt").decode("utf-8")
    assert "已使用公开可信的代码签名" in readme
    assert "尚未完成" not in readme


def test_compose_body_lists_both_hashes():
    body = publish.compose_body("Preview notes", "A" * 64, "B" * 64)
    assert "Preview notes" in body
    assert f"EXE SHA-256: `{'a' * 64}`" in body
    assert f"ZIP SHA-256: `{'b' * 64}`" in body


def test_merge_manifest_keeps_the_cdn_and_records_the_exe_asset():
    staging = {"version": VERSION, "filename": SETUP, "sha256": "a" * 64, "notes": ["n"]}
    existing = {"version": VERSION, "filename": SETUP, "sha256": "a" * 64, "size": 42,
                "url": f"https://dl.example.test/win/{SETUP}", "notes": ["n"]}
    manifest = publish.merge_manifest(staging, existing, {"tag": f"windows-v{VERSION}",
                                                          "filename": EXE, "sha256": "a" * 64})
    assert manifest["url"] == existing["url"] and manifest["size"] == 42
    assert manifest["github_file"]["filename"] == EXE
    assert list(manifest) == ["version", "filename", "sha256", "size", "url", "notes", "github_file"]
    msi = f"AwesomeSchedule-Windows-{VERSION}-x64.msi"
    existing["directory_installer"] = {"filename": msi, "url": f"https://dl.example.test/win/{msi}", "sha256": "b" * 64}
    refreshed = publish.merge_manifest(staging, existing, manifest["github_file"])
    assert refreshed["directory_installer"] == existing["directory_installer"]


def test_merge_manifest_uses_staging_for_a_new_version():
    staging = {"version": VERSION, "filename": SETUP, "sha256": "a" * 64, "size": 7,
               "url": f"https://dl.example.test/win/{SETUP}", "notes": []}
    existing = {"version": "1.6.0-preview.35", "url": "https://old.test/x.exe"}
    manifest = publish.merge_manifest(staging, existing, {"tag": f"windows-v{VERSION}",
                                                          "filename": EXE, "sha256": "a" * 64})
    assert manifest["url"].startswith("https://dl.example.test/")
    assert manifest["github_file"]["filename"] == EXE


def test_merge_manifest_keeps_the_signing_status():
    staging = {"version": VERSION, "filename": SETUP, "sha256": "a" * 64, "notes": [],
               "signing": {"status": "pending"}}
    manifest = publish.merge_manifest(staging, None, {"tag": f"windows-v{VERSION}",
                                                      "filename": EXE, "sha256": "a" * 64})
    assert manifest["signing"] == {"status": "pending"}


def test_github_token_prefers_the_environment(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    assert publish.github_token({"GITHUB_TOKEN": "from-env-file"}) == "from-env-file"
    monkeypatch.setenv("GITHUB_TOKEN", "from-process")
    assert publish.github_token({}) == "from-process"


def test_dry_run_prints_the_plan_without_a_token(tmp_path, capsys):
    staging = _staging(tmp_path)
    env = tmp_path / "empty.env"
    env.write_text("", encoding="utf-8")
    manifest_path = tmp_path / "manifest" / "release.json"
    code = publish.main([
        "--release-dir", str(tmp_path), "--env", str(env), "--manifest", str(manifest_path), "--dry-run",
    ])
    output = capsys.readouterr().out
    assert code == 0
    assert f"asset {EXE}" in output and f"asset {ZIP}" in output
    assert "dry run: no GitHub calls" in output
    assert not manifest_path.exists()
    assert staging["version"] in output


def test_main_rejects_an_installer_that_no_longer_matches_the_manifest(tmp_path, capsys):
    _staging(tmp_path)
    (tmp_path / SETUP).write_bytes(b"other bytes")
    env = tmp_path / "empty.env"
    env.write_text("", encoding="utf-8")
    code = publish.main(["--release-dir", str(tmp_path), "--env", str(env),
                         "--manifest", str(tmp_path / "m.json"), "--dry-run"])
    assert code == 2
    assert "SHA-256" in capsys.readouterr().err
