"""Built-in review criteria plus optional local skill packages (PRD 3.3 v0.2, M1-lite)."""

import json
import logging
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

MAX_SKILL_PROMPT_CHARS = 40000

BUILTIN_CRITERIA = """\
你是一名严格、务实的中文技术简历审阅顾问。只评估，不改写整份简历。
通用标准：
1. 结构：时间线是否连续，栏目是否齐全，是否有一页内可读的层次。
2. 相关性：项目与目标岗位是否匹配，重点是否靠前。
3. 证据：职责是否写清本人做了什么，结果是否有可核对的指标或交付，数字是否有口径。
4. 表达：是否有空话、重复、低信息量句子，技术名词是否有用途。
5. 区分团队成果与个人贡献；不编造公司、数字、职责。
""".strip()


@dataclass(frozen=True)
class SkillCriteria:
    id: str
    name: str
    version: str
    license: str
    prompt: str
    path: str = ""
    enabled: bool = True


class SkillRegistry:
    """Read-only local registry; full import/admission lands with M1."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = root or Path(__file__).resolve().parents[3] / "skills"

    def list_skills(self) -> list[SkillCriteria]:
        if not self.root.is_dir():
            return []
        found: list[SkillCriteria] = []
        manifests = sorted({*self.root.glob("*/skill.json"), *self.root.glob("*/*/skill.json")})
        for manifest_path in manifests:
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                logger.warning("Skipping unreadable skill manifest: %s", manifest_path)
                continue
            if not isinstance(manifest, dict):
                continue
            capabilities = manifest.get("capabilities") or ["resume.review"]
            if "resume.review" not in capabilities:
                continue
            entry = manifest_path.parent / str(manifest.get("entry") or "SKILL.md")
            try:
                prompt = entry.read_text(encoding="utf-8")[:MAX_SKILL_PROMPT_CHARS]
            except OSError:
                logger.warning("Skill entry missing: %s", entry)
                continue
            found.append(SkillCriteria(
                id=str(manifest.get("id") or manifest_path.parent.name),
                name=str(manifest.get("name") or manifest_path.parent.name),
                version=str(manifest.get("version") or "0"),
                license=str(manifest.get("license") or "unknown"),
                prompt=prompt.strip(),
                path=str(manifest_path),
                enabled=manifest.get("enabled") is not False,
            ))
        return found

    def for_review(self, *, use_skill: bool) -> list[SkillCriteria]:
        criteria = [SkillCriteria("builtin.review", "内置审阅规则", "1", "internal", BUILTIN_CRITERIA)]
        if use_skill:
            criteria.extend(skill for skill in self.list_skills()
                            if skill.enabled and self._status(skill) == "passed")
        return criteria

    @staticmethod
    def _status(skill: SkillCriteria) -> str:
        if not skill.path:
            return "pending"
        try:
            manifest = json.loads(Path(skill.path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return "pending"
        return str((manifest.get("conformance") or {}).get("status") or "pending")
