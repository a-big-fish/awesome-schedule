"""CLI for the 八股 card pipeline.

Examples:
    uv run python scripts/bagu_cards.py ingest --apply
    uv run python scripts/bagu_cards.py ingest --limit 10
    uv run python scripts/bagu_cards.py verify --evidence data/bagu/evidence.sample.json --apply
    uv run python scripts/bagu_cards.py report
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from app.core.config import Settings
from app.mapper.memory_bagu_card_mapper import MemoryBaguCardMapper
from app.mapper.postgres_bagu_card_mapper import PostgresBaguCardMapper
from app.service.bagu_parser import parse_all
from app.service.bagu_service import BaguCardService
from app.service.bagu_verifier import BaguVerifier, FileEvidenceCollector, HttpSearchCollector


def mapper_for(apply: bool):
    return PostgresBaguCardMapper(Settings()) if apply else MemoryBaguCardMapper()


def write_progress(payload: dict) -> None:
    path = Path("data/bagu/processing-progress.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def ingest(args) -> None:
    try:
        documents = parse_all()
    except Exception as error:  # keep a failed run inspectable; rerun starts from scratch safely
        write_progress({"status": "failed", "stage": "parse", "error": str(error)})
        raise
    service = BaguCardService(mapper_for(args.apply))
    result = service.ingest(documents, limit=args.limit)
    result["status"] = "applied" if args.apply else "dry-run"
    result["progress"] = service.progress()
    write_progress(result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    for document in documents:
        for card in document.cards[: max(0, args.show)]:
            print(f"[{card.verification_status}] {card.technology}/{card.topic} "
                  f"L{card.technical_depth} | {card.question[:80]} | {len(card.answer_points)} points")
    if args.apply:
        print(json.dumps(service.progress(), ensure_ascii=False, indent=2))


def verify(args) -> None:
    service = BaguCardService(mapper_for(args.apply))
    if args.evidence:
        collector = FileEvidenceCollector(args.evidence)
    else:
        base_url = os.getenv("BAGU_SEARCH_URL", "")
        if not base_url:
            raise SystemExit("缺少 BAGU_SEARCH_URL；离线验证请提供 --evidence 文件")
        collector = HttpSearchCollector(base_url, api_key=os.getenv("BAGU_SEARCH_API_KEY", ""))
    if args.card_id:
        card = service.get(args.card_id)
        if not card:
            raise SystemExit("卡片不存在")
        cards = [card]
    elif args.evidence:
        cards = [card for card in service.query(limit=500)
                 if card.content_hash in collector.by_hash]
    else:
        cards = service.query(status=None, limit=args.limit or 20)
    verifier = BaguVerifier()
    counts = {}
    for index, card in enumerate(cards):
        result = verifier.verify(card, collector)
        counts[result.status] = counts.get(result.status, 0) + 1
        if args.apply:
            service.save_verified(card)
        if index < args.show:
            print(f"{result.status:10s} {card.technology}/{card.topic} | {card.question[:70]} "
                  f"| {result.supported_points}/{len(card.answer_points)} points")
    print(json.dumps({"processed": len(cards), "by_status": counts, "applied": args.apply},
                     ensure_ascii=False, indent=2))
    write_progress({"status": "verified" if args.apply else "verify-dry-run",
                    "processed": len(cards), "by_status": counts,
                    "evidence": args.evidence or "search"})


def report(args) -> None:
    service = BaguCardService(mapper_for(args.apply))
    print(json.dumps(service.progress(), ensure_ascii=False, indent=2))
    if args.export:
        payload = {"cards": [card.model_dump(mode="json") for card in service.query(limit=args.limit or 500)]}
        Path(args.export).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print("exported:", args.export)


def review(args) -> None:
    service = BaguCardService(mapper_for(True))
    card = service.review(args.card_id, args.status, args.reason, actor="manual")
    print(json.dumps(card.model_dump(mode="json"), ensure_ascii=False, indent=2)[:2000])


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("ingest",):
        command = sub.add_parser(name)
        command.add_argument("--apply", action="store_true")
        command.add_argument("--limit", type=int)
        command.add_argument("--show", type=int, default=8)
        command.set_defaults(func=ingest)
    command = sub.add_parser("verify")
    command.add_argument("--apply", action="store_true")
    command.add_argument("--limit", type=int, default=20)
    command.add_argument("--show", type=int, default=10)
    command.add_argument("--evidence")
    command.add_argument("--card-id")
    command.set_defaults(func=verify)
    command = sub.add_parser("report")
    command.add_argument("--apply", action="store_true")
    command.add_argument("--limit", type=int, default=500)
    command.add_argument("--export")
    command.set_defaults(func=report)
    command = sub.add_parser("review")
    command.add_argument("--card-id", required=True)
    command.add_argument("--status", required=True,
                         choices=["RAW", "DRAFT", "VERIFIED", "CONFLICTED", "REJECTED"])
    command.add_argument("--reason", default="")
    command.set_defaults(func=review)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
