"""Configurable engineering thresholds for company profile aggregation (B2)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from app.core.config import Settings


PROFILE_VERSION = "b2-company-profile-v1"
NORMALIZATION_VERSION = "b2-company-normalization-v1"


@dataclass(frozen=True)
class CompanyProfileConfig:
    """Engineering sample thresholds, not statistical confidence intervals.

    The 1-2 / 3-5 / 6-10 / 11+ bands are deliberately configurable. They describe
    evidence volume in the current corpus, not a probability that a company will
    ask a particular question.
    """

    weak_max: int = 2
    preliminary_max: int = 5
    moderate_max: int = 10
    min_scope_samples: int = 3
    coverage_floor: float = 0.5
    stale_after_days: int = 730
    max_topics: int = 20
    max_patterns: int = 20
    max_questions: int = 12
    max_evidence_refs: int = 20
    profile_version: str = PROFILE_VERSION

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_settings(cls, settings: Settings) -> "CompanyProfileConfig":
        weak = max(0, int(settings.company_profile_weak_max))
        preliminary = max(weak + 1, int(settings.company_profile_preliminary_max))
        moderate = max(preliminary + 1, int(settings.company_profile_moderate_max))
        return cls(
            weak_max=weak,
            preliminary_max=preliminary,
            moderate_max=moderate,
            min_scope_samples=max(1, int(settings.company_profile_min_scope_samples)),
            stale_after_days=max(30, int(settings.company_profile_stale_after_days)),
            max_topics=max(1, int(settings.company_profile_max_topics)),
            max_patterns=max(1, int(settings.company_profile_max_patterns)),
            max_questions=max(1, int(settings.company_profile_max_questions)),
        )


CONFIDENCE_LEVELS: tuple[str, ...] = (
    "insufficient", "weak", "preliminary", "moderate", "stable",
)

SCOPE_CAPS: dict[str, str] = {
    "company_role_round": "stable",
    "company_same_role": "stable",
    "company_round": "stable",
    "company_all": "stable",
    "cross_company_same_role": "preliminary",
    "cross_company_all": "preliminary",
    "generic_fundamentals": "weak",
}

SCOPE_LABELS: dict[str, str] = {
    "company_role_round": "目标公司 + 岗位 + 轮次",
    "company_same_role": "目标公司 + 同类岗位",
    "company_round": "目标公司 + 面试轮次",
    "company_all": "目标公司全部公开面经",
    "cross_company_same_role": "跨公司同类岗位",
    "cross_company_all": "跨公司全部岗位",
    "generic_fundamentals": "通用八股（需结合候选人简历）",
}


def base_confidence(count: int, config: CompanyProfileConfig) -> str:
    if count <= 0:
        return "insufficient"
    if count <= config.weak_max:
        return "weak"
    if count <= config.preliminary_max:
        return "preliminary"
    if count <= config.moderate_max:
        return "moderate"
    return "stable"


def downgrade(level: str, steps: int = 1) -> str:
    index = CONFIDENCE_LEVELS.index(level) if level in CONFIDENCE_LEVELS else 0
    return CONFIDENCE_LEVELS[max(0, index - max(0, steps))]


def cap_level(level: str, cap: str) -> str:
    current = CONFIDENCE_LEVELS.index(level) if level in CONFIDENCE_LEVELS else 0
    ceiling = CONFIDENCE_LEVELS.index(cap) if cap in CONFIDENCE_LEVELS else current
    return CONFIDENCE_LEVELS[min(current, ceiling)]


def confidence_for_support(
    count: int,
    *,
    coverage: float,
    source: str,
    scope: str,
    config: CompanyProfileConfig,
    stale_ratio: float = 0.0,
    alias_pending: bool = False,
    inferred_only: bool = False,
    explicit_ratio: float | None = None,
) -> tuple[str, list[str]]:
    """Return a deterministic confidence band and the rules that produced it."""
    level = base_confidence(count, config)
    basis = [f"independent_experiences={count}"]
    if coverage < config.coverage_floor:
        level = downgrade(level)
        basis.append("analysis_coverage_below_floor")
    if stale_ratio > 0.5:
        level = downgrade(level)
        basis.append("majority_samples_stale")
    if alias_pending:
        level = downgrade(level)
        basis.append("company_alias_pending")
    if source == "b1_on_the_fly":
        level = cap_level(level, "preliminary")
        basis.append("b1_analysis_generated_on_the_fly")
    elif source == "fixture":
        level = cap_level(level, "preliminary")
        basis.append("fixture_analysis")
    if inferred_only:
        level = cap_level(level, "weak")
        basis.append("inferred_evidence_only")
    elif explicit_ratio is not None and explicit_ratio < 0.5:
        level = downgrade(level)
        basis.append("explicit_evidence_below_half")
    level = cap_level(level, SCOPE_CAPS.get(scope, "weak"))
    basis.append(f"scope_cap={SCOPE_CAPS.get(scope, 'weak')}")
    return level, basis
