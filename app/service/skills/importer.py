"""Import a review skill package into the read-only local registry (M1).

Only text resources are copied; executables are rejected. Imported packages stay
disabled until they pass the review admission test.
"""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ALLOWED_LICENSES = {"MIT", "Apache-2.0", "CC-BY-4.0", "CC-BY-SA-4.0"}
TEXT_SUFFIXES = {".md", ".txt", ".tex", ".html", ".css", ".json", ".yaml", ".yml"}
EXECUTABLE_SUFFIXES = {".py", ".js", ".mjs", ".sh", ".bat", ".ps1", ".exe", ".dll", ".so", ".jar"}
MAX_PACKAGE_BYTES = 2 * 1024 * 1024
MAX_ENTRY_CHARS = 40000
LICENSE_FILE = "LICENSE"


class SkillImportError(Exception):
    """The package cannot be imported safely."""


def parse_frontmatter(text: str) -> dict[str, str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    values: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            break
        key, separator, value = line.partition(":")
        if separator and key.strip():
            values[key.strip().lower()] = value.strip().strip('"\'')
    return values


def _slug(value: str, fallback: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", (value or "").strip()).strip("-.")
    return slug or fallback


def _package_files(source: Path) -> list[Path]:
    files = []
    for path in sorted(source.rglob("*")):
        if not path.is_file() or ".git" in path.parts:
            continue
        if path.name == LICENSE_FILE or path.suffix.lower() in TEXT_SUFFIXES:
            files.append(path)
        elif path.suffix.lower() in EXECUTABLE_SUFFIXES:
            raise SkillImportError(f"技能包包含可执行文件，已拒绝：{path.relative_to(source)}")
        else:
            continue
    return files


def _digest(files: list[Path], source: Path) -> str:
    digest = hashlib.sha256()
    for path in files:
        digest.update(path.relative_to(source).as_posix().encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def import_skill(source: Path | str, *, root: Path, vendor: str | None = None,
                 revision: str | None = None, name: str | None = None) -> dict:
    """Copy a local skill directory and register it as pending admission."""
    source = Path(source).resolve()
    if not source.is_dir():
        raise SkillImportError("技能包必须是一个目录（或先用 git/zip 解压）。")
    files = _package_files(source)
    total = sum(path.stat().st_size for path in files)
    if total > MAX_PACKAGE_BYTES:
        raise SkillImportError("技能包超过 2 MB，已拒绝。")
    entry = source / "SKILL.md"
    if not entry.is_file():
        raise SkillImportError("技能包缺少 SKILL.md。")
    entry_text = entry.read_text(encoding="utf-8", errors="replace")
    if len(entry_text) > MAX_ENTRY_CHARS:
        raise SkillImportError("SKILL.md 超过 40000 字，已拒绝。")
    frontmatter = parse_frontmatter(entry_text)
    manifest_path = source / "skill.json"
    manifest = {}
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise SkillImportError("skill.json 不是有效 JSON。") from exc
    license_name = str(manifest.get("license") or frontmatter.get("license") or "").strip()
    if license_name not in ALLOWED_LICENSES:
        raise SkillImportError(f"不支持的许可协议：{license_name or '未声明'}")
    skill_name = _slug(name or manifest.get("name") or frontmatter.get("name") or source.name, "skill")
    vendor_name = _slug(vendor or manifest.get("vendor") or source.parent.name, "vendor")
    digest = _digest(files, source)
    revision_name = _slug(revision or digest[:12], "0")
    skill_id = str(manifest.get("id") or f"{vendor_name}.{skill_name}")
    destination = root / vendor_name / f"{skill_name}@{revision_name}"
    if destination.exists():
        existing = destination / "skill.json"
        if existing.is_file() and json.loads(existing.read_text(encoding="utf-8")).get("sha256") == digest:
            return json.loads(existing.read_text(encoding="utf-8"))
        raise SkillImportError("目标版本目录已存在且内容不同，请换一个 revision。")

    destination.mkdir(parents=True)
    for path in files:
        target = destination / path.relative_to(source)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    record = {
        "id": skill_id,
        "name": skill_name,
        "vendor": vendor_name,
        "version": str(manifest.get("version") or "0.0.1"),
        "license": license_name,
        "entry": "SKILL.md",
        "capabilities": ["resume.review"],
        "enabled": False,
        "conformance": {"status": "pending"},
        "sha256": digest,
        "revision": revision_name,
        "source": str(source),
        "imported_at": datetime.now(timezone.utc).isoformat(),
    }
    (destination / "skill.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    _update_lock(root, record, destination)
    return record


def _update_lock(root: Path, record: dict, destination: Path) -> None:
    lock_path = root / "skills.lock"
    try:
        lock = json.loads(lock_path.read_text(encoding="utf-8")) if lock_path.is_file() else {"skills": []}
    except ValueError:
        lock = {"skills": []}
    entries = [entry for entry in lock.get("skills", [])
               if not (entry.get("id") == record["id"] and entry.get("revision") == record["revision"])]
    entries.append({
        "id": record["id"], "version": record["version"], "revision": record["revision"],
        "license": record["license"], "sha256": record["sha256"],
        "path": destination.as_posix(), "source": record["source"],
    })
    lock["skills"] = sorted(entries, key=lambda entry: (entry["id"], entry["revision"]))
    root.mkdir(parents=True, exist_ok=True)
    lock_path.write_text(json.dumps(lock, ensure_ascii=False, indent=2), encoding="utf-8")


def import_from_git(url: str, *, root: Path, ref: str | None = None, vendor: str | None = None) -> dict:
    with tempfile.TemporaryDirectory() as temp:
        target = Path(temp) / "skill"
        command = ["git", "clone", "--depth", "1"]
        if ref:
            command += ["--branch", ref]
        command += [url, str(target)]
        try:
            subprocess.run(command, check=True, capture_output=True, timeout=300)
        except (OSError, subprocess.SubprocessError) as exc:
            raise SkillImportError(f"无法拉取技能包：{exc}") from exc
        return import_skill(target, root=root, vendor=vendor, revision=ref)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Import a resume-review skill package.")
    parser.add_argument("source", help="本地目录或 git URL")
    parser.add_argument("--vendor")
    parser.add_argument("--revision")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[3] / "skills"))
    parser.add_argument("--admit", action="store_true", help="导入后立即运行准入测试")
    args = parser.parse_args(argv)
    root = Path(args.root)
    try:
        if args.source.startswith(("http://", "https://", "git@")):
            record = import_from_git(args.source, root=root, ref=args.revision, vendor=args.vendor)
        else:
            record = import_skill(args.source, root=root, vendor=args.vendor, revision=args.revision)
    except SkillImportError as exc:
        print(f"导入失败：{exc}", file=sys.stderr)
        return 1
    print(f"已导入 {record['id']}@{record['revision']}（{record['license']}），状态 pending")
    if args.admit:
        from app.core.dependencies import get_ai_interview_provider
        from app.service.skills.admission import run_admission

        package = root / record["vendor"] / f"{record['name']}@{record['revision']}"
        result = run_admission(package, get_ai_interview_provider())
        print(f"准入结果：{result['status']} {result.get('note', '')}")
        return 0 if result["status"] == "passed" else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
