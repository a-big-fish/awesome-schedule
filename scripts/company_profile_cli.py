"""Admin CLI for company aliases and company profiles (task B2).

Examples:
    uv run python scripts/company_profile_cli.py show --company 字节跳动
    uv run python scripts/company_profile_cli.py show --company 字节 --role 后端开发 --round 一面
    uv run python scripts/company_profile_cli.py refresh --company 字节跳动 --force
    uv run python scripts/company_profile_cli.py aliases --pending
    uv run python scripts/company_profile_cli.py confirm-alias --company-id huawei --alias 华为科技
"""

from __future__ import annotations

import argparse
import json

from app.core.dependencies import (
    get_company_normalization_service, get_company_profile_service,
)


def _print(value) -> None:
    if isinstance(value, str):
        print(value)
        return
    print(json.dumps(value, ensure_ascii=False, indent=2, default=str))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    show = sub.add_parser("show", help="show one deterministic company profile")
    show.add_argument("--company", required=True)
    show.add_argument("--role", default=None)
    show.add_argument("--round", default=None)
    show.add_argument("--department", default=None)
    show.add_argument("--recruitment", default=None,
                      help="internship | campus | experienced | all")
    show.add_argument("--no-degrade", action="store_true")
    show.add_argument("--force", action="store_true")
    show.add_argument("--json", action="store_true")

    resolve = sub.add_parser("resolve", help="resolve a raw company name")
    resolve.add_argument("--company", required=True)

    refresh = sub.add_parser("refresh", help="incrementally rebuild company snapshots")
    refresh.add_argument("--company", action="append", default=None,
                         help="raw name or canonical id; repeatable")
    refresh.add_argument("--force", action="store_true")

    aliases = sub.add_parser("aliases", help="list pending or all aliases")
    aliases.add_argument("--pending", action="store_true")
    aliases.add_argument("--company-id", default=None)

    confirm = sub.add_parser("confirm-alias", help="mark a pending alias confirmed")
    confirm.add_argument("--company-id", required=True)
    confirm.add_argument("--alias", required=True)
    confirm.add_argument("--refresh", action="store_true",
                         help="invalidate the company's cached profiles")

    reject = sub.add_parser("reject-alias", help="mark an alias rejected")
    reject.add_argument("--company-id", required=True)
    reject.add_argument("--alias", required=True)

    add = sub.add_parser("add-alias", help="add or update a manual alias")
    add.add_argument("--company-id", required=True)
    add.add_argument("--alias", required=True)
    add.add_argument("--type", default="abbreviation",
                     choices=["full_name", "abbreviation", "english", "historical",
                              "brand", "recruiting_entity", "annotation", "observed"])
    add.add_argument("--status", default="confirmed", choices=["confirmed", "pending"])

    invalidate = sub.add_parser("invalidate", help="delete cached profile snapshots")
    invalidate.add_argument("--company", action="append", default=None)

    args = parser.parse_args()
    normalization = get_company_normalization_service()
    service = get_company_profile_service()
    normalization.ensure_seeded()

    if args.command == "show":
        profile = service.get_profile(
            args.company, role=args.role, round=args.round,
            department=args.department, recruitment=args.recruitment,
            allow_degrade=not args.no_degrade, force=args.force)
        if args.json:
            _print(profile.model_dump(mode="json"))
        else:
            _print({
                "company": profile.company_name,
                "company_id": profile.company_id,
                "alias": profile.company_alias,
                "match_status": profile.match_status,
                "profile_scope": profile.profile_scope,
                "requested_scope": profile.requested_scope,
                "requested_scope_sample_count": profile.requested_scope_sample_count,
                "degraded_from": profile.degraded_from,
                "recruitment_scope": profile.recruitment_scope,
                "sample_count": profile.sample_count,
                "analysis_coverage": profile.analysis_coverage,
                "confidence_level": profile.confidence_level,
                "confidence_basis": profile.confidence_basis,
                "analysis_source": profile.analysis_source,
                "preferred_topics": [
                    {"technology": item.technology,
                     "independent_experience_count": item.independent_experience_count,
                     "question_count": item.question_count,
                     "confidence_level": item.confidence_level}
                    for item in profile.preferred_topics
                ],
                "preferred_assessment_intents": [
                    {"assessment_intent": item.assessment_intent, "label": item.label,
                     "independent_experience_count": item.independent_experience_count,
                     "confidence_level": item.confidence_level}
                    for item in profile.preferred_assessment_intents
                ],
                "observed_follow_up_patterns": [
                    {"path": item.path,
                     "supporting_experience_count": item.supporting_experience_count,
                     "explicit_evidence_count": item.explicit_evidence_count,
                     "inferred_evidence_count": item.inferred_evidence_count,
                     "confidence_level": item.confidence_level,
                     "warnings": item.warnings}
                    for item in profile.observed_follow_up_patterns
                ],
                "warnings": profile.warnings,
                "scope_note": profile.scope_note,
            })
        return 0

    if args.command == "resolve":
        _print(service.resolve_company(args.company).model_dump(mode="json"))
        return 0

    if args.command == "refresh":
        report = service.refresh(args.company, force=args.force)
        _print(report.model_dump(mode="json"))
        return 0

    if args.command == "aliases":
        rows = normalization.list_entities()
        if args.company_id:
            rows = [entity for entity in rows if entity.company_id == args.company_id]
        if args.pending:
            _print(normalization.list_pending_aliases())
        else:
            _print([
                {
                    "company_id": entity.company_id,
                    "canonical_name": entity.canonical_name,
                    "status": entity.status,
                    "merge_policy": entity.merge_policy,
                    "parent_company_id": entity.parent_company_id,
                    "aliases": [
                        {"value": alias.value, "status": alias.status,
                         "alias_type": alias.alias_type, "source": alias.source}
                        for alias in entity.aliases
                    ],
                }
                for entity in rows
            ])
        return 0

    if args.command == "confirm-alias":
        alias = normalization.review_alias(args.company_id, args.alias, "confirmed")
        service.reload_aliases()
        result = {"company_id": args.company_id, "alias": alias.model_dump(mode="json")}
        if args.refresh:
            result["refresh"] = service.refresh(
                [args.company_id], force=True).model_dump(mode="json")
        _print(result)
        return 0

    if args.command == "reject-alias":
        alias = normalization.review_alias(args.company_id, args.alias, "rejected")
        service.reload_aliases()
        _print({"company_id": args.company_id, "alias": alias.model_dump(mode="json")})
        return 0

    if args.command == "add-alias":
        alias = normalization.add_alias(args.company_id, args.alias,
                                        alias_type=args.type, status=args.status)
        service.reload_aliases()
        _print({"company_id": args.company_id, "alias": alias.model_dump(mode="json")})
        return 0

    if args.command == "invalidate":
        _print({"deleted_snapshots": service.invalidate(args.company)})
        return 0

    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
