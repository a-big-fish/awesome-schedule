#!/usr/bin/env python3
"""Stage a signed Android APK and optionally publish its update feed to R2."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

from publish_r2 import (
    IMMUTABLE, NO_CACHE, REPO_ROOT, PublishError, file_sha256, make_client,
    read_env, upload_plan, verify_public, write_manifest,
)

PACKAGE = "xyz.hunaochufang.awesomeinterview"
ABIS = {"arm64-v8a", "armeabi-v7a", "x86_64", "x86"}
PREFIX = "android/"
APK_MIME = "application/vnd.android.package-archive"
UPDATE_HOST = "cfr2.hunaochufang.xyz"
MAX_RELEASE_NOTES = 6
MAX_RELEASE_NOTE_LENGTH = 160


def run(*args: str) -> str:
    """Read packaging tool output with a stable locale and no shell."""
    result = subprocess.run(args, encoding="utf-8", errors="replace",
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    if result.returncode:
        raise PublishError(result.stdout.strip() or f"检查工具退出代码 {result.returncode}")
    return result.stdout


def read_apk(apk: Path, tools: Path) -> dict:
    """Verify the APK, then derive the feed from its real package metadata."""
    if not apk.is_file() or not 0 < apk.stat().st_size <= 512 * 1024 * 1024:
        raise PublishError("APK 不存在或大小超出更新支持范围")
    suffix = ".exe" if os.name == "nt" else ""
    badging = run(str(tools / f"aapt{suffix}"), "dump", "badging", str(apk))
    package = re.search(r"^package: name='([^']+)' versionCode='([0-9]+)' versionName='([^']+)'",
                        badging, re.MULTILINE)
    native = re.findall(r"'([^']+)'", next(
        (line for line in badging.splitlines() if line.startswith("native-code:")), ""))
    min_sdk = re.search(r"^sdkVersion:'([0-9]+)'", badging, re.MULTILINE)
    if (not package or package[1] not in {PACKAGE, PACKAGE + ".acceptance"}
            or int(package[2]) <= 0 or len(package[3]) > 128
            or len(native) != 1 or native[0] not in ABIS or not min_sdk):
        raise PublishError("APK 包名、版本、最低系统版本或 ABI 不符合更新契约")
    java_home = os.getenv("JAVA_HOME")
    java = str(Path(java_home) / "bin" / f"java{suffix}") if java_home else "java"
    verified = run(java, "-jar", str(tools / "lib" / "apksigner.jar"),
                   "verify", "--print-certs", str(apk))
    signers = re.findall(r"^Signer #\d+ certificate SHA-256 digest: ([a-fA-F0-9]{64})$",
                         verified, re.MULTILINE)
    if len(signers) != 1:
        raise PublishError("更新要求 APK 具有一个可验证的签名证书")
    digest = file_sha256(apk).lower()
    return {
        "schema_version": 1, "package_name": package[1], "version_code": int(package[2]),
        "version_name": package[3], "abi": native[0], "min_sdk": int(min_sdk[1]),
        "filename": f"AwesomeSchedule-Android-{package[2]}-{native[0]}-{digest[:16]}.apk",
        "size": apk.stat().st_size, "sha256": digest, "signer_sha256": signers[0].lower(),
    }


def verify_channel_build(apk: Path, tools: Path) -> None:
    """Reject local development builds before changing either update feed."""
    suffix = ".exe" if os.name == "nt" else ""
    badging = run(str(tools / f"aapt{suffix}"), "dump", "badging", str(apk))
    if "application-debuggable" in badging:
        raise PublishError("公开更新必须使用不可调试的 Release APK")
    with zipfile.ZipFile(apk) as archive:
        production = False
        for name in archive.namelist():
            if not re.fullmatch(r"classes[0-9]*[.]dex", name):
                continue
            data = archive.read(name)
            if b"https://example.invalid" in data:
                raise PublishError("APK 仍含默认服务地址，请设置 serverOrigin")
            production |= b"https://schedule.hunaochufang.xyz" in data
        if not production:
            raise PublishError("未找到正式服务地址，请检查 serverOrigin")


def read_current(client, bucket: str, key: str) -> dict | None:
    try:
        response = client.get_object(Bucket=bucket, Key=key)
    except client.exceptions.ClientError as exc:
        if exc.response.get("Error", {}).get("Code") in {"404", "NoSuchKey", "NotFound"}:
            return None
        raise
    with response["Body"] as body:
        return json.load(body)


def verify_upgrade(current: dict | None, manifest: dict) -> None:
    if current is None or current == manifest:
        return
    if manifest["signer_sha256"] != current.get("signer_sha256"):
        raise PublishError("新 APK 的证书与此渠道当前版本不同")
    if manifest["version_code"] <= current.get("version_code", 0):
        raise PublishError("版本号必须高于此渠道当前版本")


def publish(staged: Path, feed: Path, manifest: dict, env: dict) -> None:
    base = env.get("R2_PUBLIC_BASE_URL", f"https://{UPDATE_HOST}").rstrip("/")
    parsed = urlsplit(base)
    if parsed.scheme != "https" or parsed.netloc != UPDATE_HOST or parsed.path or parsed.query or parsed.fragment:
        raise PublishError(f"客户端更新源为 https://{UPDATE_HOST}/android/，请使用同一 R2 域名")
    client, bucket = make_client(env), env["R2_BUCKET"]
    feed_key = PREFIX + feed.name
    verify_upgrade(read_current(client, bucket, feed_key), manifest)

    apk_plan = [(staged, PREFIX + staged.name, APK_MIME, IMMUTABLE)]
    try:
        upload_plan(client, bucket, apk_plan, force=False, part_size=5 * 1024 * 1024, concurrency=2)
    except PublishError as exc:
        # Retrying an upload can reuse the same content-addressed object.
        if "R2 上已存在 " not in str(exc):
            raise
    verify_public(base, apk_plan)

    feed_plan = [(feed, feed_key, "application/json", NO_CACHE)]
    # Publish the pointer only after the signed APK is available on the CDN.
    verify_upgrade(read_current(client, bucket, feed_key), manifest)
    upload_plan(client, bucket, feed_plan, force=True)
    verify_public(base, feed_plan)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apk", type=Path, required=True)
    parser.add_argument("--build-tools", type=Path, required=True)
    parser.add_argument("--stage-dir", type=Path, default=REPO_ROOT / "dist" / "android-release")
    parser.add_argument("--env", type=Path, default=REPO_ROOT / ".env")
    parser.add_argument("--release-note", action="append", default=[],
                        help="添加一条应用内可见的版本说明，可重复传入，最多 6 条")
    parser.add_argument("--publish", action="store_true", help="显式上传到 R2，默认只生成本地发布目录")
    args = parser.parse_args()
    try:
        notes = [note.strip() for note in args.release_note]
        if len(notes) > MAX_RELEASE_NOTES or any(
            not note or len(note) > MAX_RELEASE_NOTE_LENGTH or len(note.splitlines()) != 1 for note in notes
        ):
            raise PublishError("版本说明最多 6 条，每条须为 1–160 字的单行文本")
        manifest = read_apk(args.apk.resolve(), args.build_tools.resolve())
        if notes:
            manifest["release_notes"] = notes
        if args.publish and manifest["package_name"] != PACKAGE:
            raise PublishError("验收 APK 仅允许本地暂存")
        if args.publish:
            verify_channel_build(args.apk.resolve(), args.build_tools.resolve())
        args.stage_dir.mkdir(parents=True, exist_ok=True)
        staged = args.stage_dir / manifest["filename"]
        if staged.resolve() != args.apk.resolve():
            shutil.copyfile(args.apk, staged)
        feed = args.stage_dir / f"latest-{manifest['abi']}.json"
        write_manifest(feed, manifest)
        if args.publish:
            publish(staged, feed, manifest, read_env(args.env))
        else:
            print("本地暂存完成")
    except (PublishError, OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
