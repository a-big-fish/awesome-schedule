"""Admission test: a package may be enabled only after producing an anchored review."""

import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path

from app.controller.schema.review_dto import ReviewInput
from app.service.resume_assistant_service import ResumeContext
from app.service.review.context import review_messages
from app.service.review.orchestrator import parse_json
from app.service.review.validator import validate_report
from app.service.skills.registry import SkillCriteria

FIXTURE = ResumeContext(page_count=1, pages={
    1: "负责订单系统重构，QPS 从 800 提升到 2400，延迟 p99 从 1.2s 降到 320ms。",
})
INPUT = ReviewInput(version="conformance", jd="Java 后端：要求高并发与消息队列。",
                    role="Java", requirements="按契合岗位审。",
                    use_skill=True, use_experiences=False)
TIMEOUT_SECONDS = 120.0


async def _collect(stream) -> str:
    chunks: list[str] = []
    async for chunk in stream:
        chunks.append(chunk)
    return "".join(chunks)


def _write_conformance(package: Path, status: str, note: str, count: int) -> dict:
    manifest_path = package / "skill.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["conformance"] = {
        "status": status,
        "note": note,
        "suggestions": count,
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


async def admit(package: Path, provider) -> dict:
    manifest = json.loads((package / "skill.json").read_text(encoding="utf-8"))
    prompt = (package / "SKILL.md").read_text(encoding="utf-8", errors="replace")
    skill = SkillCriteria(
        id=manifest.get("id", package.name), name=manifest.get("name", package.name),
        version=str(manifest.get("version", "0")), license=manifest.get("license", "unknown"),
        prompt=prompt,
    )
    messages = review_messages(FIXTURE, INPUT, [], [skill])
    status, note, count = "failed", "", 0
    try:
        text = await asyncio.wait_for(_collect(provider.stream(messages, None)), timeout=TIMEOUT_SECONDS)
        report = validate_report(parse_json(text), FIXTURE)
        count = len(report.suggestions)
        if count:
            status, note = "passed", f"anchored suggestions={count}"
        else:
            note = "no suggestion anchored to the resume"
    except Exception as exc:  # noqa: BLE001 - admission reports, never raises
        note = f"{type(exc).__name__}: {exc}"[:300]
    manifest = _write_conformance(package, status, note, count)
    if status == "passed":
        # Passing admission makes the package usable; the settings UI can still disable it.
        manifest["enabled"] = True
        (package / "skill.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"status": status, "note": note, "suggestions": count,
            "id": manifest.get("id"), "conformance": manifest["conformance"]}


def run_admission(package: Path | str, provider) -> dict:
    """Sync wrapper for CLI use; tests call ``admit`` inside their own loop."""
    package = Path(package)
    if not (package / "skill.json").is_file():
        raise FileNotFoundError(f"技能包未导入：{package}")
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(admit(package, provider))
    raise RuntimeError("run_admission 不能在事件循环内调用，请使用 admit。")
