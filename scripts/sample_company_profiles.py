"""Read-only real-data sampling for task B2 company profiles.

This script reads public interview experiences and questions from PostgreSQL and
runs the aggregation with in-memory company/profile stores. It never writes to the
production tables and never prints note text, resumes, owner IDs or API keys.

Usage:
    uv run python scripts/sample_company_profiles.py
    uv run python scripts/sample_company_profiles.py --companies 字节跳动,腾讯,美团
"""

from __future__ import annotations

import argparse
import json
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.core.config import Settings
from app.mapper.experience_analysis_reader import B1ExperienceAnalysisReader
from app.mapper.memory_company_profile_mapper import MemoryCompanyProfileMapper
from app.mapper.postgres_interview_experience_mapper import PostgresInterviewExperienceMapper
from app.service.company_profile.config import CompanyProfileConfig
from app.service.company_profile.normalization import CompanyNormalizationService
from app.service.company_profile.service import CompanyProfileService


DEFAULT_COMPANIES = [
    "字节跳动", "腾讯", "美团", "京东", "百度", "快手", "小红书", "虾皮Shopee",
    "蚂蚁集团", "华为", "拼多多", "阿里巴巴", "滴滴", "DeepSeek", "用友金融",
    "TikTok", "北京某小厂",
]


def _now() -> datetime:
    return datetime.now(ZoneInfo("Asia/Shanghai"))


def _profile_summary(profile) -> dict:
    return {
        "company_id": profile.company_id,
        "company_name": profile.company_name,
        "company_alias": profile.company_alias,
        "match_status": profile.match_status,
        "profile_scope": profile.profile_scope,
        "requested_scope": profile.requested_scope,
        "requested_scope_sample_count": profile.requested_scope_sample_count,
        "requested_scope_analyzed_count": profile.requested_scope_analyzed_count,
        "role_scope": profile.role_scope,
        "round_scope": profile.round_scope,
        "recruitment_scope": profile.recruitment_scope,
        "sample_count": profile.sample_count,
        "analyzed_experience_count": profile.analyzed_experience_count,
        "unanalyzed_experience_count": profile.unanalyzed_experience_count,
        "analysis_coverage": profile.analysis_coverage,
        "confidence_level": profile.confidence_level,
        "confidence_basis": profile.confidence_basis,
        "analysis_source": profile.analysis_source,
        "analysis_versions": profile.analysis_versions,
        "domain_coverage_count": profile.domain_coverage_count,
        "technical_depth_distribution": profile.technical_depth_distribution,
        "time_distribution": profile.time_distribution,
        "recruitment_type_distribution": profile.recruitment_type_distribution,
        "latest_experience_at": profile.latest_experience_at.isoformat()
        if profile.latest_experience_at else None,
        "degraded_from": profile.degraded_from,
        "scope_note": profile.scope_note,
        "warnings": profile.warnings,
        "preferred_topics": [
            {
                "technology": item.technology,
                "independent_experience_count": item.independent_experience_count,
                "eligible_experience_count": item.eligible_experience_count,
                "question_count": item.question_count,
                "confidence_level": item.confidence_level,
                "depth_distribution": item.depth_distribution,
            }
            for item in profile.preferred_topics[:10]
        ],
        "preferred_assessment_intents": [
            {
                "assessment_intent": item.assessment_intent,
                "label": item.label,
                "independent_experience_count": item.independent_experience_count,
                "question_count": item.question_count,
                "confidence_level": item.confidence_level,
            }
            for item in profile.preferred_assessment_intents[:8]
        ],
        "observed_follow_up_patterns": [
            {
                "path": item.path,
                "supporting_experience_count": item.supporting_experience_count,
                "explicit_evidence_count": item.explicit_evidence_count,
                "inferred_evidence_count": item.inferred_evidence_count,
                "depth_gain_distribution": item.depth_gain_distribution,
                "confidence_level": item.confidence_level,
                "warnings": item.warnings,
            }
            for item in profile.observed_follow_up_patterns[:6]
        ],
        "follow_up_focus": [
            {
                "technology": item.technology,
                "supporting_experience_count": item.supporting_experience_count,
                "explicit_evidence_count": item.explicit_evidence_count,
                "inferred_evidence_count": item.inferred_evidence_count,
                "average_depth_gain": item.average_depth_gain,
                "confidence_level": item.confidence_level,
            }
            for item in profile.follow_up_focus[:6]
        ],
        "representative_question_count": len(profile.representative_question_ids),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--companies", default=",".join(DEFAULT_COMPANIES),
                        help="comma-separated raw company names")
    parser.add_argument("--output-dir", default="docs/company-profile")
    args = parser.parse_args()

    started = time.perf_counter()
    settings = Settings()
    source = PostgresInterviewExperienceMapper(settings=settings)
    public_experiences = source.list_public_experiences()
    raw_names = sorted({(item.company or "").strip() for item in public_experiences
                        if (item.company or "").strip()})
    question_counts = source.count_public_questions()

    profile_mapper = MemoryCompanyProfileMapper()
    normalization = CompanyNormalizationService(profile_mapper)
    normalization.ensure_seeded(raw_names)
    service = CompanyProfileService(
        source, profile_mapper, normalization, B1ExperienceAnalysisReader(None),
        CompanyProfileConfig.from_settings(settings))

    dataset = service.dataset_stats()
    mappings = []
    status_counts = Counter()
    match_type_counts = Counter()
    for raw in raw_names:
        match = normalization.resolve(raw, register_pending=True)
        status_counts[match.status] += 1
        match_type_counts[match.match_type] += 1
        mappings.append({
            "raw_name": raw,
            "company_id": match.company_id,
            "canonical_name": match.canonical_name,
            "match_type": match.match_type,
            "status": match.status,
            "merge_policy": match.merge_policy,
            "department_annotation": match.department_annotation,
            "warnings": match.warnings,
        })

    entities = normalization.list_entities()
    aliases = [alias for entity in entities for alias in entity.aliases]
    normalization_stats = {
        "raw_company_names": len(raw_names),
        "entities": len(entities),
        "confirmed_entities": sum(1 for entity in entities if entity.status == "confirmed"),
        "pending_entities": sum(1 for entity in entities if entity.status == "pending"),
        "archived_entities": sum(1 for entity in entities if entity.status == "archived"),
        "aliases": len(aliases),
        "confirmed_aliases": sum(1 for alias in aliases if alias.status == "confirmed"),
        "pending_aliases": sum(1 for alias in aliases if alias.status == "pending"),
        "raw_status": dict(status_counts),
        "raw_match_types": dict(match_type_counts),
    }

    profiles = []
    for company in [item.strip() for item in args.companies.split(",") if item.strip()]:
        company_profile = service.get_profile(company)
        scoped = service.get_profile(company, role="后端开发", round="一面")
        profiles.append({
            "requested": company,
            "company_level": _profile_summary(company_profile),
            "backend_first_round": _profile_summary(scoped),
        })

    corpus = {
        "public_experiences": len(public_experiences),
        "public_questions": sum(question_counts.get(item.id, 0)
                                for item in public_experiences),
        "raw_companies": len(raw_names),
        "public_experiences_with_questions": sum(
            1 for item in public_experiences if question_counts.get(item.id, 0)),
        "public_experiences_without_questions": sum(
            1 for item in public_experiences if not question_counts.get(item.id, 0)),
    }
    result = {
        "generated_at": _now().isoformat(),
        "source": "PostgreSQL public interview experiences (read-only)",
        "storage_backend": settings.storage_backend,
        "corpus": corpus,
        "dataset": dataset,
        "normalization": normalization_stats,
        "raw_company_mappings": mappings,
        "profiles": profiles,
        "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        "privacy": "Only public experiences; no note text, owner IDs, resumes or keys are emitted.",
    }

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "real-data-sample.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# B2 真实数据抽检（只读）",
        "",
        f"- 生成时间：{result['generated_at']}",
        f"- 数据源：{result['source']}",
        f"- 公开面经：{corpus['public_experiences']} 篇；公开题目：{corpus['public_questions']} 道",
        f"- 原始公司名：{corpus['raw_companies']} 个",
        f"- 已分析独立面经：{dataset['analyzed_experiences']}；未分析：{dataset['unanalyzed_experiences']}",
        f"- 关系证据分布：{dataset['relations']}",
        f"- 分析来源：{dataset['analysis_sources']}",
        f"- 公司实体：确认 {normalization_stats['confirmed_entities']}，待审核 "
        f"{normalization_stats['pending_entities']}，归档 {normalization_stats['archived_entities']}",
        f"- 原始名解析：{normalization_stats['raw_status']}；匹配方式：{normalization_stats['raw_match_types']}",
        "",
        "## 代表性公司（公司级）",
        "",
        "| 公司 | 样本 | 目标层级样本 | 已分析 | 覆盖率 | 置信度 | 范围 | 首选技术点 | 追问路径数 |",
        "| --- | ---: | ---: | ---: | ---: | --- | --- | --- | ---: |",
    ]
    for row in profiles:
        profile = row["company_level"]
        topics = "、".join(
            f"{topic['technology']}({topic['independent_experience_count']})"
            for topic in profile["preferred_topics"][:5]) or "无"
        lines.append(
            f"| {profile['company_name']} | {profile['sample_count']} | "
            f"{profile['requested_scope_sample_count']} | "
            f"{profile['analyzed_experience_count']} | {profile['analysis_coverage']:.0%} | "
            f"{profile['confidence_level']} | {profile['profile_scope']} | {topics} | "
            f"{len(profile['observed_follow_up_patterns'])} |")
    lines.extend([
        "",
        "## 岗位/轮次抽检（后端开发 + 一面）",
        "",
        "| 公司 | 实际范围 | 样本 | 目标层级样本 | 置信度 | 降级自 | 首选技术点 |",
        "| --- | --- | ---: | ---: | --- | --- | --- |",
    ])
    for row in profiles:
        profile = row["backend_first_round"]
        topics = "、".join(
            f"{topic['technology']}({topic['independent_experience_count']})"
            for topic in profile["preferred_topics"][:5]) or "无"
        lines.append(
            f"| {profile['company_name']} | {profile['profile_scope']} | "
            f"{profile['sample_count']} | {profile['requested_scope_sample_count']} | "
            f"{profile['confidence_level']} | "
            f"{profile['degraded_from'] or '-'} | {topics} |")
    lines.extend([
        "",
        "## 招聘类型分布（公司级）",
        "",
        "| 公司 | 分布 |",
        "| --- | --- |",
    ])
    for row in profiles[:8]:
        profile = row["company_level"]
        distribution = profile.get("recruitment_type_distribution") or {}
        rendered = "、".join(f"{key}({value})" for key, value in distribution.items()) or "无"
        lines.append(f"| {profile['company_name']} | {rendered} |")
    lines.extend([
        "",
        "## 公司名归一化示例",
        "",
        "| 原始名 | 规范 ID | 规范名 | 方式 | 状态 | 备注 |",
        "| --- | --- | --- | --- | --- | --- |",
    ])
    for row in mappings:
        if row["raw_name"] in {
            "字节", "字节跳动", "字节跳动（中国交易与广告）", "虾皮Shopee",
            "moka", "Moka", "用友", "用友金融", "TikTok", "北京某小厂",
            "柠檬微趣  面试", "浩鲸7.29", "同花顺安卓",
        }:
            note = "；".join(row["warnings"]) or "-"
            lines.append(
                f"| {row['raw_name']} | {row['company_id']} | {row['canonical_name']} | "
                f"{row['match_type']} | {row['status']} | {note} |")
    lines.extend([
        "",
        "## 结论与限制",
        "",
        "- 技术点支持数按独立面经计数，同一篇面经内大量题目不会放大权重。",
        "- EXPLICIT/INFERRED 分开统计；RELATED/UNKNOWN 不进入追问路径。",
        "- 本次运行使用 B1 同一版本的离线分析器即时生成缺失分析，未写回 B1；"
        "因此画像标记 `b1_analysis_not_persisted`，置信度上限为 preliminary。",
        "- 未生成任何“公司有 X% 概率追问某技术”的概率；仅输出观察到的路径、支持次数和工程置信度。",
        "- 不包含私有面经、正文、作者 ID、简历或密钥。",
        "",
    ])
    (output_dir / "real-data-sample.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({
        "output": str(output_dir / "real-data-sample.json"),
        "markdown": str(output_dir / "real-data-sample.md"),
        "duration_ms": result["duration_ms"],
        "corpus": corpus,
        "dataset": dataset,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
