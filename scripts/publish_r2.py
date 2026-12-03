#!/usr/bin/env python3
"""Publish the Windows installer and signed Velopack feed to Cloudflare R2.

The packaging script (`windows/scripts/Package-Velopack.ps1`) produces a staging
directory with `release.json`, `releases.win.json`, `releases.win.json.sig`, the
`*-full.nupkg` and the `*Setup.exe`. This script validates those files, uploads
them under `win/` on R2, writes `data/windows-release/release.json` with the CDN
`url` and `size`, optionally copies the artifacts into the local fallback
directory, and verifies the public URLs.

Examples:
    python scripts/publish_r2.py --release-dir windows/artifacts/velopack-1.6.0-preview.36/release
    python scripts/publish_r2.py --release-dir data/windows-release --dry-run
    python scripts/publish_r2.py --release-dir ... --github-file-tag windows-v1.6.0-preview.36 \\
        --github-file-filename AwesomeSchedule-Windows-1.6.0-preview.36-x64.exe --github-file-sha256 <sha>

Credentials come from `.env` (`R2_ENDPOINT`, `R2_BUCKET`, `R2_ACCESS_KEY_ID`,
`R2_SECRET_ACCESS_KEY`, `R2_PUBLIC_BASE_URL`); they are never printed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import time
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
LOCAL_RELEASE_DIR = REPO_ROOT / "data" / "windows-release"
PUBLIC_PREFIX = "win/"
IMMUTABLE = "public, max-age=31536000, immutable"
NO_CACHE = "no-cache"
OCTET = "application/octet-stream"

sys.path.insert(0, str(REPO_ROOT))
from app.service.windows_release_service import WindowsGithubDownload, WindowsRelease  # noqa: E402


class PublishError(RuntimeError):
    """A publish step could not be completed; nothing is silently skipped."""


def read_env(path: Path) -> dict[str, str]:
    """Small .env reader: comments/blank lines ignored, surrounding quotes removed."""
    values: dict[str, str] = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise PublishError(f"无法读取环境文件 {path}: {exc}") from exc
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key.startswith("export "):
            key = key[len("export "):].strip()
        values[key] = value.strip().strip('"').strip("'")
    return values


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def load_json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PublishError(f"无法读取 {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise PublishError(f"{path} 不是 JSON 对象")
    return value


def full_asset(feed: dict) -> dict:
    assets = feed.get("Assets")
    if not isinstance(assets, list):
        raise PublishError("releases.win.json 缺少 Assets")
    full = [asset for asset in assets if asset.get("Type") == "Full"]
    if len(full) != 1:
        raise PublishError(f"releases.win.json 应恰好有一个 Full 包，实际 {len(full)} 个")
    return full[0]


def validate_artifacts(release_dir: Path) -> tuple[dict, dict, list[tuple[Path, str, str, str]]]:
    """Check the staging files against the manifest and the signed feed."""
    release_path = release_dir / "release.json"
    feed_path = release_dir / "releases.win.json"
    signature = release_dir / "releases.win.json.sig"
    for path in (release_path, feed_path, signature):
        if not path.is_file():
            raise PublishError(f"发布目录缺少 {path.name}")
    release = load_json(release_path)
    feed = load_json(feed_path)
    try:
        metadata = WindowsRelease.model_validate(release)
    except Exception as exc:  # pydantic ValidationError
        raise PublishError(f"release.json 无效: {exc}") from exc

    installer = release_dir / metadata.filename
    if not installer.is_file():
        raise PublishError(f"发布目录缺少安装包 {metadata.filename}")
    actual_size = installer.stat().st_size
    actual_sha = file_sha256(installer)
    if metadata.size is not None and metadata.size != actual_size:
        raise PublishError(f"release.json 的 size={metadata.size} 与实际 {actual_size} 不一致")
    if actual_sha != metadata.sha256.upper():
        raise PublishError("安装包 SHA-256 与 release.json 不一致")

    asset = full_asset(feed)
    if str(asset.get("Version")) != metadata.version:
        raise PublishError(f"feed 版本 {asset.get('Version')} 与 release.json {metadata.version} 不一致")
    package = release_dir / str(asset.get("FileName") or "")
    if not package.is_file():
        raise PublishError(f"发布目录缺少完整包 {asset.get('FileName')}")
    package_size = package.stat().st_size
    if package_size != int(asset.get("Size") or -1):
        raise PublishError("完整包大小与 releases.win.json 不一致")
    if file_sha256(package) != str(asset.get("SHA256") or "").upper():
        raise PublishError("完整包 SHA-256 与 releases.win.json 不一致")

    plan = [
        (feed_path, PUBLIC_PREFIX + feed_path.name, "application/json", NO_CACHE),
        (signature, PUBLIC_PREFIX + signature.name, OCTET, NO_CACHE),
        (package, PUBLIC_PREFIX + package.name, OCTET, IMMUTABLE),
        (installer, PUBLIC_PREFIX + installer.name, OCTET, IMMUTABLE),
    ]
    if metadata.directory_installer:
        msi = release_dir / metadata.directory_installer.filename
        expected = f"AwesomeSchedule-Windows-{metadata.version}-x64.msi"
        if msi.name != expected or not msi.is_file():
            raise PublishError(f"发布目录缺少同版本 MSI {expected}")
        if file_sha256(msi) != metadata.directory_installer.sha256.upper():
            raise PublishError("MSI SHA-256 与 release.json 不一致")
        plan.append((msi, PUBLIC_PREFIX + msi.name, OCTET, IMMUTABLE))
    return release, feed, plan


def build_manifest(release: dict, installer_size: int, public_base: str,
                   existing: dict | None, github_file: dict | None) -> dict:
    """Merge the staging manifest with the CDN URL and the GitHub mirror entry."""
    manifest = {key: release[key] for key in ("version", "filename", "sha256", "notes", "signing") if key in release}
    manifest["size"] = installer_size
    manifest["url"] = f"{public_base.rstrip('/')}/{PUBLIC_PREFIX}{release['filename']}"
    if directory_installer := release.get("directory_installer"):
        manifest["directory_installer"] = {
            **directory_installer,
            "url": f"{public_base.rstrip('/')}/{PUBLIC_PREFIX}{directory_installer['filename']}",
        }
    elif existing and existing.get("version") == release.get("version") and existing.get("directory_installer"):
        manifest["directory_installer"] = existing["directory_installer"]
    if github_file is not None:
        manifest["github_file"] = github_file
    elif release.get("github_file") or release.get("github_zip"):
        manifest["github_file"] = release.get("github_file") or release.get("github_zip")
    elif existing and existing.get("version") == release.get("version"):
        existing_mirror = existing.get("github_file") or existing.get("github_zip")
        if existing_mirror:
            manifest["github_file"] = existing_mirror
    try:
        WindowsRelease.model_validate(manifest)
    except Exception as exc:
        raise PublishError(f"合并后的 release.json 无效: {exc}") from exc
    ordered = {key: manifest[key] for key in ("version", "filename", "sha256", "size", "url", "notes", "signing", "github_file", "directory_installer")
               if key in manifest}
    return ordered


def make_client(env: dict[str, str]):
    import boto3

    missing = [key for key in ("R2_ENDPOINT", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET")
               if not env.get(key)]
    if missing:
        raise PublishError("缺少 R2 配置: " + ", ".join(missing))
    return boto3.client(
        "s3",
        endpoint_url=env["R2_ENDPOINT"],
        aws_access_key_id=env["R2_ACCESS_KEY_ID"],
        aws_secret_access_key=env["R2_SECRET_ACCESS_KEY"],
        region_name="auto",
    )


def upload_plan(client, bucket: str, plan: list[tuple[Path, str, str, str]], *, force: bool,
                part_size: int = 8 * 1024 * 1024, concurrency: int = 4) -> None:
    from boto3.s3.transfer import TransferConfig

    config = TransferConfig(multipart_threshold=part_size, multipart_chunksize=part_size,
                            max_concurrency=concurrency)
    for path, key, content_type, cache in plan:
        try:
            existing = client.head_object(Bucket=bucket, Key=key)
        except client.exceptions.ClientError as exc:
            code = exc.response.get("Error", {}).get("Code")
            if code not in {"404", "NoSuchKey", "NotFound"}:
                raise PublishError(f"无法检查 {key}: {code}") from exc
            existing = None
        if existing is not None and not force:
            raise PublishError(f"R2 上已存在 {key}；确认覆盖请加 --force")
        started = time.time()
        client.upload_file(str(path), bucket, key, ExtraArgs={
            "ContentType": content_type,
            "CacheControl": cache,
        }, Config=config)
        elapsed = max(time.time() - started, 0.001)
        mib = path.stat().st_size / (1024 * 1024)
        print(f"uploaded {key}  {mib:.1f} MiB  {mib / elapsed * 1024:.0f} KiB/s")


def write_manifest(path: Path, manifest: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"manifest {path}")


def copy_local(plan: list[tuple[Path, str, str, str]], target: Path) -> None:
    """Keep one installable copy for the "本站直连" fallback and feed migration."""
    target.mkdir(parents=True, exist_ok=True)
    for path, _key, _content_type, _cache in plan:
        if path.parent == target or path.suffix.lower() == ".msi":
            continue
        shutil.copy2(path, target / path.name)
        print(f"local copy {path.name}")


def verify_public(public_base: str, plan: list[tuple[Path, str, str, str]]) -> None:
    base = public_base.rstrip("/") + "/"
    failures: list[str] = []
    for path, key, _content_type, _cache in plan:
        url = base + key
        request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "publish-r2"})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                length = response.headers.get("Content-Length")
                status = response.status
        except Exception as exc:  # network and HTTP errors
            failures.append(f"HEAD {key}: {exc}")
            continue
        if status != 200 or int(length or -1) != path.stat().st_size:
            failures.append(f"HEAD {key}: status={status} length={length} expected={path.stat().st_size}")
            continue
        print(f"verified {key}")
    for path, key, _content_type, _cache in plan:
        if path.suffix.lower() not in {".exe", ".msi"}:
            continue
        request = urllib.request.Request(base + key, headers={"Range": "bytes=0-1023", "User-Agent": "publish-r2"})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                remote = response.read(1024)
        except Exception as exc:
            failures.append(f"RANGE {key}: {exc}")
        else:
            with path.open("rb") as source:
                expected = source.read(1024)
            if remote != expected:
                failures.append(f"RANGE {key}: 前缀字节不一致")
            else:
                print(f"verified range {key}")
    if failures:
        raise PublishError("公开地址校验失败:\n" + "\n".join(failures))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Publish Windows artifacts to Cloudflare R2.")
    parser.add_argument("--release-dir", type=Path, default=LOCAL_RELEASE_DIR)
    parser.add_argument("--env", type=Path, default=REPO_ROOT / ".env")
    parser.add_argument("--public-base", default=None, help="默认取 .env 的 R2_PUBLIC_BASE_URL")
    parser.add_argument("--github-file-tag")
    parser.add_argument("--github-file-filename")
    parser.add_argument("--github-file-sha256")
    parser.add_argument("--github-zip-tag", help="兼容旧参数，等价于 --github-file-tag")
    parser.add_argument("--github-zip-filename", help="兼容旧参数，等价于 --github-file-filename")
    parser.add_argument("--github-zip-sha256", help="兼容旧参数，等价于 --github-file-sha256")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--no-verify", action="store_true")
    parser.add_argument("--no-keep-local", action="store_true")
    args = parser.parse_args(argv)

    try:
        env = read_env(args.env)
        public_base = args.public_base or env.get("R2_PUBLIC_BASE_URL", "")
        if not public_base.startswith("https://"):
            raise PublishError("缺少 HTTPS 的 R2_PUBLIC_BASE_URL（或 --public-base）")
        release, _feed, plan = validate_artifacts(args.release_dir)
        file_triple = (args.github_file_tag, args.github_file_filename, args.github_file_sha256)
        zip_triple = (args.github_zip_tag, args.github_zip_filename, args.github_zip_sha256)
        if any(file_triple) and any(zip_triple):
            raise PublishError("--github-file-* 与 --github-zip-* 不能同时使用")
        triple = file_triple if any(file_triple) else zip_triple
        if any(triple) and not all(triple):
            raise PublishError("--github-file-* 需要 tag、filename 和 sha256 同时提供")
        github_file = None
        if all(triple):
            github_file = WindowsGithubDownload(tag=triple[0], filename=triple[1], sha256=triple[2]).model_dump()
        manifest_path = LOCAL_RELEASE_DIR / "release.json"
        existing = load_json(manifest_path) if manifest_path.is_file() else None
        installer_size = (args.release_dir / release["filename"]).stat().st_size
        manifest = build_manifest(release, installer_size, public_base, existing, github_file)

        for path, key, content_type, cache in plan:
            print(f"plan {key}  {path.stat().st_size} bytes  {content_type}  {cache}")
        if args.dry_run:
            print(json.dumps(manifest, ensure_ascii=False, indent=2))
            print("dry run: nothing uploaded")
            return 0

        client = make_client(env)
        upload_plan(client, env["R2_BUCKET"], plan, force=args.force)
        if not args.no_verify:
            verify_public(public_base, plan)
        write_manifest(manifest_path, manifest)
        if not args.no_keep_local:
            copy_local(plan, LOCAL_RELEASE_DIR)
        if "github_file" not in manifest:
            print("reminder: 建好 GitHub Release 后用 --github-file-* 再跑一次，或手工补 release.json 的 github_file")
        print("done")
        return 0
    except PublishError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
