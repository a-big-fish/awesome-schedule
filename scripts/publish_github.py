#!/usr/bin/env python3
"""Create/refresh the GitHub Release assets and link the EXE from release.json.

For each Windows version this:
1. reuses (or creates) the `windows-v<version>` release;
2. uploads the Setup EXE as `AwesomeSchedule-Windows-<version>-x64.exe`;
3. uploads a ZIP wrapping the same EXE (unless `--skip-zip`);
4. writes both SHA-256 values into the release notes;
5. records the EXE asset in `data/windows-release/release.json` as `github_file`
   (the download page then offers a one-click GitHub EXE).

Token resolution: `GITHUB_TOKEN` in `.env`/environment, otherwise the credential
stored for github.com by Git Credential Manager (local fallback). Tokens are
never printed.

Examples:
    python scripts/publish_github.py --release-dir windows/artifacts/velopack-1.6.0-preview.36/release --notes ./release-notes.md --dry-run
    python scripts/publish_github.py --release-dir windows/artifacts/velopack-1.6.0-preview.36/release --notes ./release-notes.md
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
REPO_ROOT = Path(__file__).resolve().parents[1]
LOCAL_RELEASE_DIR = REPO_ROOT / "data" / "windows-release"
DEFAULT_REPO = "a-big-fish/awesome-schedule"
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(REPO_ROOT))

from app.service.windows_release_service import WindowsRelease  # noqa: E402
from publish_r2 import PublishError, file_sha256, load_json, read_env, write_manifest  # noqa: E402


def tag_for(version: str) -> str:
    return f"windows-v{version}"


def exe_asset_name(version: str) -> str:
    return f"AwesomeSchedule-Windows-{version}-x64.exe"


def zip_asset_name(version: str) -> str:
    return f"AwesomeSchedule-Windows-{version}-x64.zip"


def github_token(env: dict[str, str]) -> str:
    token = (env.get("GITHUB_TOKEN") or os.environ.get("GITHUB_TOKEN") or "").strip()
    if token:
        return token
    try:
        result = subprocess.run(
            ["git", "credential", "fill"],
            input="protocol=https\nhost=github.com\n\n",
            text=True, capture_output=True, timeout=20,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"},
        )
    except (OSError, subprocess.SubprocessError):
        result = None
    if result is not None:
        for line in result.stdout.splitlines():
            if line.startswith("password="):
                return line.split("=", 1)[1].strip()
    raise PublishError("缺少 GITHUB_TOKEN（.env 或环境变量），也没有可用的本机 GitHub 凭据")


def api(token: str, method: str, path: str, payload: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(
        "https://api.github.com" + path, data=data, method=method,
        headers={"Authorization": f"token {token}", "Accept": "application/vnd.github+json",
                 "Content-Type": "application/json", "User-Agent": "awesome-release"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", "replace")
        try:
            parsed = json.loads(body)
        except json.JSONDecodeError:
            parsed = {"message": body[:300]}
        return error.code, parsed
    except urllib.error.URLError as error:
        raise PublishError(f"无法连接 GitHub API: {error.reason}") from error


def ensure_release(token: str, repo: str, tag: str, name: str, body: str,
                   prerelease: bool) -> dict:
    status, release = api(token, "GET", f"/repos/{repo}/releases/tags/{tag}")
    if status == 200:
        return release
    if status != 404:
        raise PublishError(f"查询 Release 失败: {status} {release.get('message')}")
    status, release = api(token, "POST", f"/repos/{repo}/releases", {
        "tag_name": tag, "name": name, "body": body, "draft": False, "prerelease": prerelease,
    })
    if status not in (200, 201):
        raise PublishError(f"创建 Release 失败: {status} {release.get('message')}")
    print(f"created release {tag}")
    return release


def upload_asset(token: str, repo: str, release: dict, path: Path, name: str, force: bool) -> dict:
    existing = next((asset for asset in release.get("assets", []) if asset.get("name") == name), None)
    if existing is not None:
        if existing.get("size") == path.stat().st_size:
            print(f"skip {name} (same size already uploaded)")
            return existing
        if not force:
            raise PublishError(f"Release 已有同名资产 {name} 但大小不同；确认覆盖请加 --force")
        status, result = api(token, "DELETE", f"/repos/{repo}/releases/assets/{existing['id']}")
        if status not in (200, 204):
            raise PublishError(f"删除旧资产失败: {status} {result.get('message')}")
    size = path.stat().st_size
    connection = http.client.HTTPSConnection("uploads.github.com", timeout=180)
    connection.putrequest(
        "POST",
        f"/repos/{repo}/releases/{release['id']}/assets?name={urllib.parse.quote(name)}",
    )
    connection.putheader("Authorization", f"token {token}")
    connection.putheader("Accept", "application/vnd.github+json")
    connection.putheader("Content-Type", "application/octet-stream")
    connection.putheader("Content-Length", str(size))
    connection.putheader("User-Agent", "awesome-release")
    connection.endheaders()
    sent = 0
    with path.open("rb") as source:
        while True:
            chunk = source.read(1024 * 1024)
            if not chunk:
                break
            connection.send(chunk)
            previous, sent = sent, sent + len(chunk)
            if sent // (10 * 1024 * 1024) != previous // (10 * 1024 * 1024):
                print(f"  {name}: {sent // 1048576} MiB", flush=True)
    response = connection.getresponse()
    body = response.read().decode("utf-8", "replace")
    if response.status not in (200, 201):
        raise PublishError(f"上传 {name} 失败: {response.status} {body[:300]}")
    asset = json.loads(body)
    print(f"uploaded {name}  {size} bytes")
    release.setdefault("assets", []).append(asset)
    return asset


def build_zip(installer: Path, target: Path, *, version: str, sha256: str, signed: bool = False) -> Path:
    notice = ("本版本已使用公开可信的代码签名。" if signed else
              "本版本尚未完成公开可信的代码签名，Windows 可能提示“未知发布者”。\n"
              "这不是文件损坏：请核对上述 SHA-256，或从 GitHub 源码自行构建。\n"
              "签名证书正在申请中，完成后会替换本安装包。")
    readme = (f"Awesome Schedule Windows {version}\n"
              f"安装包：{installer.name}\n"
              f"SHA-256：{sha256.upper()}\n"
              "源码与构建：https://github.com/a-big-fish/awesome-schedule\n\n"
              f"{notice}\n")
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_STORED) as archive:
        archive.write(installer, arcname=installer.name)
        archive.writestr("README.txt", readme)
    return target


def compose_body(notes: str, exe_sha: str, zip_sha: str | None) -> str:
    parts = [notes.strip()] if notes.strip() else []
    parts.append(f"EXE SHA-256: `{exe_sha.lower()}`")
    if zip_sha:
        parts.append(f"ZIP SHA-256: `{zip_sha.lower()}`")
    return "\n\n".join(parts)


def merge_manifest(staging: dict, existing: dict | None, github_file: dict) -> dict:
    base = existing if existing and existing.get("version") == staging.get("version") else staging
    manifest = {key: base[key] for key in ("version", "filename", "sha256", "size", "url", "notes", "signing")
                if key in base}
    manifest["github_file"] = github_file
    try:
        WindowsRelease.model_validate(manifest)
    except Exception as exc:
        raise PublishError(f"合并后的 release.json 无效: {exc}") from exc
    return {key: manifest[key] for key in ("version", "filename", "sha256", "size", "url", "notes", "signing", "github_file")
            if key in manifest}


def verify_assets(assets: list[dict]) -> None:
    failures = []
    for asset in assets:
        request = urllib.request.Request(asset["browser_download_url"], method="HEAD",
                                         headers={"User-Agent": "publish-github"})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                status = response.status
                length = response.headers.get("Content-Length")
        except Exception as exc:
            failures.append(f"{asset['name']}: {exc}")
            continue
        if status != 200 or int(length or -1) != asset["size"]:
            failures.append(f"{asset['name']}: status={status} length={length} expected={asset['size']}")
        else:
            print(f"verified {asset['name']}")
    if failures:
        raise PublishError("GitHub 资产校验失败:\n" + "\n".join(failures))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Publish the Windows GitHub release assets.")
    parser.add_argument("--release-dir", type=Path, default=LOCAL_RELEASE_DIR)
    parser.add_argument("--env", type=Path, default=REPO_ROOT / ".env")
    parser.add_argument("--manifest", type=Path, default=LOCAL_RELEASE_DIR / "release.json")
    parser.add_argument("--repo", default=DEFAULT_REPO)
    parser.add_argument("--tag", default=None)
    parser.add_argument("--name", default=None)
    parser.add_argument("--notes", type=Path, default=None)
    parser.add_argument("--zip", type=Path, default=None, help="使用已有 ZIP，而不是现场打包")
    parser.add_argument("--prerelease", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--no-verify", action="store_true")
    parser.add_argument("--skip-zip", action="store_true")
    args = parser.parse_args(argv)

    try:
        env = read_env(args.env)
        staging = load_json(args.release_dir / "release.json")
        try:
            metadata = WindowsRelease.model_validate(staging)
        except Exception as exc:
            raise PublishError(f"release.json 无效: {exc}") from exc
        installer = args.release_dir / metadata.filename
        if not installer.is_file():
            raise PublishError(f"发布目录缺少 {metadata.filename}")
        if file_sha256(installer) != metadata.sha256.upper():
            raise PublishError("安装包 SHA-256 与 release.json 不一致")

        tag = args.tag or tag_for(metadata.version)
        name = args.name or f"Windows {metadata.version}"
        exe_name = exe_asset_name(metadata.version)
        zip_name = None if args.skip_zip else zip_asset_name(metadata.version)
        notes = args.notes.read_text(encoding="utf-8-sig") if args.notes else "\n".join(
            f"- {note}" for note in (staging.get("notes") or []))
        existing = load_json(args.manifest) if args.manifest.is_file() else None
        github_file = {"tag": tag, "filename": exe_name, "sha256": metadata.sha256.upper()}
        manifest = merge_manifest(staging, existing, github_file)
        if "url" not in manifest:
            print("warning: release.json 缺少 CDN url；先运行 publish_r2.py 完成 R2 发布")

        print(f"release {tag} ({name})")
        print(f"asset {exe_name}  {installer.stat().st_size} bytes")
        if zip_name:
            print(f"asset {zip_name}  (ZIP wrapping {installer.name})")
        if args.dry_run:
            print(json.dumps(manifest, ensure_ascii=False, indent=2))
            print("dry run: no GitHub calls")
            return 0

        token = github_token(env)
        release = ensure_release(token, args.repo, tag, name, "", bool(args.prerelease))
        exe_asset = upload_asset(token, args.repo, release, installer, exe_name, args.force)
        assets = [exe_asset]
        zip_asset = None
        zip_sha = None
        temporary: tempfile.TemporaryDirectory | None = None
        try:
            zip_path = args.zip
            if zip_name:
                if zip_path is not None and not zip_path.is_file():
                    raise PublishError(f"ZIP 不存在: {zip_path}")
                if zip_path is None:
                    temporary = tempfile.TemporaryDirectory()
                    zip_path = build_zip(installer, Path(temporary.name) / zip_name,
                                      version=metadata.version, sha256=metadata.sha256,
                                      signed=(staging.get("signing") or {}).get("status") == "signed")
                zip_sha = file_sha256(zip_path)
                zip_asset = upload_asset(token, args.repo, release, zip_path, zip_name, args.force)
                assets.append(zip_asset)
        finally:
            if temporary is not None:
                temporary.cleanup()

        if zip_asset is not None:
            digest = str(zip_asset.get("digest") or "")
            if digest.startswith("sha256:"):
                zip_sha = digest.split(":", 1)[1].upper()
        body = compose_body(notes, metadata.sha256, zip_sha)
        status, updated = api(token, "PATCH", f"/repos/{args.repo}/releases/{release['id']}", {"body": body})
        if status != 200:
            raise PublishError(f"更新 Release 说明失败: {status} {updated.get('message')}")
        write_manifest(args.manifest, manifest)
        if not args.no_verify:
            verify_assets(assets)
        print("done")
        return 0
    except PublishError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
