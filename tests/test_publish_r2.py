"""Publish helper: validation, manifest merge and dry-run without touching R2."""

import importlib.util
import json
from pathlib import Path

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "publish_r2.py"
_spec = importlib.util.spec_from_file_location("publish_r2", SCRIPT)
publish = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(publish)

VERSION = "1.6.0-preview.36"
EXE = f"AwesomeSchedule-Windows-{VERSION}-x64-Setup.exe"
NUPKG = f"AwesomeInterviewWindows-{VERSION}-full.nupkg"
ZIP = f"AwesomeSchedule-Windows-{VERSION}-x64.zip"


def _staging(root: Path) -> tuple[Path, Path]:
    installer = root / EXE
    installer.write_bytes(b"fixture exe")
    package = root / NUPKG
    package.write_bytes(b"fixture package")
    (root / "releases.win.json").write_text(json.dumps({"Assets": [{
        "Version": VERSION, "Type": "Full", "FileName": NUPKG,
        "SHA256": publish.file_sha256(package), "Size": package.stat().st_size,
    }]}), encoding="utf-8")
    (root / "releases.win.json.sig").write_bytes(b"signature")
    (root / "release.json").write_text(json.dumps({
        "version": VERSION, "filename": EXE, "sha256": publish.file_sha256(installer),
        "size": installer.stat().st_size, "notes": ["fixture"],
    }), encoding="utf-8")
    return installer, package


def test_read_env_ignores_comments_and_unquotes_values(tmp_path):
    path = tmp_path / ".env"
    path.write_text(
        "# comment\nR2_BUCKET=awesome-schedule\n"
        'R2_PUBLIC_BASE_URL="https://cfr2.example.test"\n'
        "export R2_ACCOUNT_ID='account'\n",
        encoding="utf-8",
    )
    values = publish.read_env(path)
    assert values["R2_BUCKET"] == "awesome-schedule"
    assert values["R2_PUBLIC_BASE_URL"] == "https://cfr2.example.test"
    assert values["R2_ACCOUNT_ID"] == "account"


def test_validate_artifacts_requires_matching_checksums_and_builds_the_plan(tmp_path):
    installer, package = _staging(tmp_path)
    release, feed, plan = publish.validate_artifacts(tmp_path)
    assert release["version"] == VERSION and feed["Assets"][0]["FileName"] == NUPKG
    assert [key for _path, key, _type, _cache in plan] == [
        "win/releases.win.json", "win/releases.win.json.sig", f"win/{NUPKG}", f"win/{EXE}",
    ]
    assert plan[0][3] == "no-cache" and plan[-1][3].startswith("public, max-age")
    package.write_bytes(b"tampered")
    with pytest.raises(publish.PublishError, match="大小|SHA-256"):
        publish.validate_artifacts(tmp_path)


def test_validate_artifacts_rejects_an_installer_that_does_not_match_its_manifest(tmp_path):
    installer, _package = _staging(tmp_path)
    installer.write_bytes(b"other bytes")
    with pytest.raises(publish.PublishError, match="size|SHA-256"):
        publish.validate_artifacts(tmp_path)


def test_msi_upload_requires_the_current_version_and_matching_checksum(tmp_path):
    installer, _ = _staging(tmp_path)
    path = tmp_path / f"AwesomeSchedule-Windows-{VERSION}-x64.msi"
    path.write_bytes(b"fixture msi")
    manifest_path = tmp_path / "release.json"
    release = publish.load_json(manifest_path)
    release["directory_installer"] = {"filename": path.name, "sha256": publish.file_sha256(path)}
    manifest_path.write_text(json.dumps(release), encoding="utf-8")
    _, _, plan = publish.validate_artifacts(tmp_path)
    assert plan[-1][0] == path
    manifest = publish.build_manifest(release, installer.stat().st_size, "https://dl.example.test", None, None)
    assert manifest["directory_installer"]["url"] == f"https://dl.example.test/win/{path.name}"
    path.write_bytes(b"tampered")
    with pytest.raises(publish.PublishError, match="MSI SHA-256"):
        publish.validate_artifacts(tmp_path)


def test_manifest_adds_cdn_url_and_preserves_a_matching_github_mirror(tmp_path):
    release = {"version": VERSION, "filename": EXE, "sha256": "a" * 64, "notes": ["n"]}
    existing = {"version": VERSION, "github_zip": {"tag": f"windows-v{VERSION}", "filename": ZIP, "sha256": "b" * 64}}
    manifest = publish.build_manifest(release, 123, "https://cfr2.example.test/", existing, None)
    assert manifest["size"] == 123
    assert manifest["url"] == f"https://cfr2.example.test/win/{EXE}"
    assert manifest["github_file"] == existing["github_zip"]
    assert list(manifest) == ["version", "filename", "sha256", "size", "url", "notes", "github_file"]


def test_manifest_drops_a_github_mirror_from_the_previous_version():
    release = {"version": VERSION, "filename": EXE, "sha256": "a" * 64, "notes": ["n"]}
    existing = {"version": "1.6.0-preview.35", "github_file": {
        "tag": "windows-v1.6.0-preview.35", "filename": "AwesomeSchedule-Windows-1.6.0-preview.35-x64.exe",
        "sha256": "b" * 64,
    }}
    manifest = publish.build_manifest(release, 1, "https://cfr2.example.test", existing, None)
    assert "github_file" not in manifest


def test_manifest_accepts_an_explicit_github_mirror():
    release = {"version": VERSION, "filename": EXE, "sha256": "a" * 64, "notes": []}
    exe_asset = f"AwesomeSchedule-Windows-{VERSION}-x64.exe"
    manifest = publish.build_manifest(release, 1, "https://cfr2.example.test", None, {
        "tag": f"windows-v{VERSION}", "filename": exe_asset, "sha256": "c" * 64,
    })
    assert manifest["github_file"]["filename"] == exe_asset


def test_manifest_migrates_a_legacy_github_zip_staging_key():
    release = {"version": VERSION, "filename": EXE, "sha256": "a" * 64, "notes": [],
               "github_zip": {"tag": f"windows-v{VERSION}", "filename": ZIP, "sha256": "d" * 64}}
    manifest = publish.build_manifest(release, 1, "https://cfr2.example.test", None, None)
    assert manifest["github_file"]["filename"] == ZIP


def test_manifest_preserves_the_pending_signing_status():
    release = {"version": VERSION, "filename": EXE, "sha256": "a" * 64, "notes": [],
               "signing": {"status": "pending"}}
    manifest = publish.build_manifest(release, 1, "https://cfr2.example.test", None, None)
    assert manifest["signing"] == {"status": "pending"}


def test_dry_run_prints_the_plan_and_writes_nothing(tmp_path, capsys, monkeypatch):
    _staging(tmp_path)
    live = tmp_path / "local-release"
    live.mkdir()
    (live / "release.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(publish, "LOCAL_RELEASE_DIR", live)
    env = tmp_path / "test.env"
    env.write_text("R2_PUBLIC_BASE_URL=https://cfr2.example.test\n", encoding="utf-8")
    before = (publish.LOCAL_RELEASE_DIR / "release.json").read_bytes()
    code = publish.main(["--release-dir", str(tmp_path), "--env", str(env), "--dry-run"])
    output = capsys.readouterr().out
    assert code == 0 and "dry run: nothing uploaded" in output
    assert f"https://cfr2.example.test/win/{EXE}" in output
    assert (publish.LOCAL_RELEASE_DIR / "release.json").read_bytes() == before
