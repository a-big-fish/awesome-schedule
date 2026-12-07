"""CLI for offline interview experience analysis (task B1).

Examples:
    uv run python scripts/interview_analysis.py ingest --limit 20
    uv run python scripts/interview_analysis.py ingest --apply
    uv run python scripts/interview_analysis.py report --apply
    uv run python scripts/interview_analysis.py review --relation-id <id> --status approved
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.core.config import Settings
from app.core.performance import timed_postgres_connect
from app.mapper.memory_interview_analysis_mapper import MemoryInterviewAnalysisMapper
from app.mapper.postgres_interview_analysis_mapper import PostgresInterviewAnalysisMapper
from app.mapper.postgres_interview_experience_mapper import PostgresInterviewExperienceMapper
from app.service.interview_analysis_service import InterviewAnalysisService
from psycopg.rows import dict_row


def mappers(apply: bool):
    if not apply:
        return MemoryInterviewAnalysisMapper(), PostgresInterviewExperienceMapper(settings=Settings()), None
    context = timed_postgres_connect(Settings().postgres_dsn, row_factory=dict_row)
    shared = _SharedConnection(context)
    analysis = PostgresInterviewAnalysisMapper(
        Settings(), connection_factory=lambda: shared)
    experience = PostgresInterviewExperienceMapper(
        Settings(), connection_factory=lambda: shared)
    return analysis, experience, shared


class _SharedConnection:
    """Keep one pooled connection for the whole sequential batch."""

    def __init__(self, context) -> None:
        self.context = context
        self.raw = context.__enter__() if hasattr(context, "__enter__") else context

    def __enter__(self):
        return self.raw

    def __exit__(self, *_args):
        return False

    def close(self) -> None:
        if hasattr(self.context, "__exit__"):
            self.context.__exit__(None, None, None)


def write_progress(payload: dict) -> None:
    path = Path("data/interview-analysis-progress.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def ingest(args) -> None:
    analysis_mapper, experience_mapper, connection = mappers(args.apply)
    service = InterviewAnalysisService(analysis_mapper, experience_mapper)
    experiences = [experience for experience in service.public_experiences()
                   if experience.is_public is True]
    experiences = experiences[:args.limit] if args.limit else experiences
    stats = {"experiences": 0, "inserted": 0, "updated": 0, "skipped": 0, "failed": 0}
    failures_path = Path("data/interview-analysis-failures.jsonl")
    try:
        for experience in experiences:
            try:
                questions = experience_mapper.list_questions(experience.id, experience.owner_id)
                status, analysis = service.analyze(experience, questions, force=args.force)
                stats[status] = stats.get(status, 0) + 1
                stats["experiences"] += 1
                if stats["experiences"] <= args.show:
                    print(f"{status:8s} {experience.company or '-'} | {experience.title[:70]} | "
                          f"{len(questions)} questions | explicit={analysis.quality.explicit_relation_count} "
                          f"inferred={analysis.quality.inferred_relation_count}")
            except Exception as error:  # noqa: BLE001 - keep the batch running
                stats["failed"] += 1
                with failures_path.open("a", encoding="utf-8") as file:
                    file.write(json.dumps({"experience_id": experience.id, "error": str(error)},
                                          ensure_ascii=False) + "\n")
                print(f"FAILED {experience.id}: {error}")
    finally:
        if connection is not None:
            connection.close()
    stats["status"] = "applied" if args.apply else "dry-run"
    stats["progress"] = analysis_mapper.stats()
    write_progress(stats)
    print(json.dumps(stats, ensure_ascii=False, indent=2))


def report(args) -> None:
    analysis_mapper, _, connection = mappers(args.apply)
    try:
        stats = analysis_mapper.stats()
        print(json.dumps(stats, ensure_ascii=False, indent=2))
        write_progress({"status": "reported", **stats})
        if args.export:
            payload = {"qualities": [item.model_dump(mode="json")
                                     for item in analysis_mapper.all_qualities(limit=args.limit or 1000)]}
            Path(args.export).write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                                         encoding="utf-8")
            print("exported:", args.export)
    finally:
        if connection is not None:
            connection.close()


def review(args) -> None:
    analysis_mapper, _, connection = mappers(True)
    try:
        relation = analysis_mapper.review_relation(args.relation_id, args.status, args.reason)
        if not relation:
            raise SystemExit("关系不存在")
        print(json.dumps(relation.model_dump(mode="json"), ensure_ascii=False, indent=2)[:2000])
    finally:
        connection.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    command = sub.add_parser("ingest")
    command.add_argument("--apply", action="store_true")
    command.add_argument("--limit", type=int)
    command.add_argument("--force", action="store_true")
    command.add_argument("--show", type=int, default=8)
    command.set_defaults(func=ingest)
    command = sub.add_parser("report")
    command.add_argument("--apply", action="store_true")
    command.add_argument("--limit", type=int, default=1000)
    command.add_argument("--export")
    command.set_defaults(func=report)
    command = sub.add_parser("review")
    command.add_argument("--relation-id", required=True)
    command.add_argument("--status", required=True, choices=["approved", "rejected"])
    command.add_argument("--reason", default="")
    command.set_defaults(func=review)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
