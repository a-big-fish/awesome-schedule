"""Skill package import and admission tests (PRD 3.3 M1)."""

import asyncio
import json
from pathlib import Path

import pytest

from app.service.skills.admission import admit
from app.service.skills.importer import SkillImportError, import_skill
from app.service.skills.registry import SkillRegistry

FIXTURE_TEXT = "负责订单系统重构，QPS 从 800 提升到 2400，延迟 p99 从 1.2s 降到 320ms。"


def make_package(root: Path, name: str = "resume-engineering", license_name: str = "MIT") -> Path:
    package = root / "src" / name
    package.mkdir(parents=True)
    (package / "SKILL.md").write_text(
        f"---\nname: {name}\nlicense: {license_name}\n---\n按 STAR 结构审阅，指出缺少的结果与口径。",
        encoding="utf-8")
    (package / "LICENSE").write_text(f"{license_name} License", encoding="utf-8")
    references = package / "references"
    references.mkdir()
    (references / "rules.md").write_text("结构规则：背景、职责、行动、结果。", encoding="utf-8")
    return package


def payload(original: str) -> dict:
    return {
        "schema": "ReviewReport.v1",
        "summary": {"verdict": "整体可用", "highlights": [], "risks": []},
        "suggestions": [{
            "category": "project", "original": original, "issue": "缺少口径",
            "advice": "补改造前的 QPS", "severity": "high", "source": "jd",
        }],
    }


class FakeProvider:
    name = "fake"

    def __init__(self, data: dict) -> None:
        self.data = data

    async def stream(self, messages, config=None, **kwargs):
        yield json.dumps(self.data, ensure_ascii=False)


def test_import_copies_text_resources_and_writes_lock(tmp_path):
    package = make_package(tmp_path)
    root = tmp_path / "skills"
    record = import_skill(package, root=root, vendor="offerhunter")
    assert record["license"] == "MIT"
    assert record["conformance"]["status"] == "pending"
    destination = root / "offerhunter" / f"resume-engineering@{record['revision']}"
    assert (destination / "SKILL.md").is_file()
    assert (destination / "references" / "rules.md").is_file()
    lock = json.loads((root / "skills.lock").read_text(encoding="utf-8"))
    assert lock["skills"][0]["id"] == record["id"]
    assert lock["skills"][0]["revision"] == record["revision"]
    again = import_skill(package, root=root, vendor="offerhunter")
    assert again["revision"] == record["revision"]
    assert len(json.loads((root / "skills.lock").read_text(encoding="utf-8"))["skills"]) == 1


def test_import_rejects_bad_license_and_executables(tmp_path):
    bad_license = make_package(tmp_path / "a", license_name="GPL-3.0")
    with pytest.raises(SkillImportError, match="许可"):
        import_skill(bad_license, root=tmp_path / "skills-a")

    executable = make_package(tmp_path / "b")
    (executable / "run.py").write_text("print('no')", encoding="utf-8")
    with pytest.raises(SkillImportError, match="可执行"):
        import_skill(executable, root=tmp_path / "skills-b")


def test_admission_passes_anchored_review_and_enables_package(tmp_path):
    package = make_package(tmp_path)
    root = tmp_path / "skills"
    record = import_skill(package, root=root, vendor="v")
    destination = root / "v" / f"resume-engineering@{record['revision']}"
    result = asyncio.run(admit(destination, FakeProvider(payload("QPS 从 800 提升到 2400"))))
    assert result["status"] == "passed"
    manifest = json.loads((destination / "skill.json").read_text(encoding="utf-8"))
    assert manifest["conformance"]["status"] == "passed"
    assert manifest["enabled"] is True
    registry = SkillRegistry(root=root)
    assert [skill.id for skill in registry.for_review(use_skill=True)] == ["builtin.review", record["id"]]


def test_admission_fails_when_nothing_anchors_to_the_resume(tmp_path):
    package = make_package(tmp_path)
    root = tmp_path / "skills"
    record = import_skill(package, root=root, vendor="v")
    destination = root / "v" / f"resume-engineering@{record['revision']}"
    result = asyncio.run(admit(destination, FakeProvider(payload("简历中不存在的句子"))))
    assert result["status"] == "failed"
    manifest = json.loads((destination / "skill.json").read_text(encoding="utf-8"))
    assert manifest["conformance"]["status"] == "failed"
    registry = SkillRegistry(root=root)
    assert [skill.id for skill in registry.for_review(use_skill=True)] == ["builtin.review"]
