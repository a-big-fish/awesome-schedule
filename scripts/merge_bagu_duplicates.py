"""Merge the three remaining high-confidence duplicate 八股 cards.

The old card keeps its stable ID/question; the newer verified answer and source
replace its content, and the duplicate is marked REJECTED with an audit trail.
"""

from __future__ import annotations

import argparse
import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.core.config import Settings
from app.mapper.postgres_bagu_card_mapper import PostgresBaguCardMapper
from app.model.bagu_card import BaguReviewRecord

PAIRS = [
    ("java_concurrency", "synchronized 与 ReentrantLock 的区别？",
     "synchronized和reentrantlock区别?"),
    ("network", "HTTP 与 HTTPS 的区别", "HTTP和HTTPS 的区别?"),
    ("mysql", "b+ 树与 b 树的区别？", "B+树和B树的区别"),
]
REASON = "duplicate merge: keep old canonical card, use newer verified answer/source"


def _norm(value: str) -> str:
    return re.sub(r"[\s\u3000·•:：;；,，。.！!？?/\\|（）()\[\]【】\"'“”‘’\-_]+",
                  "", (value or "").casefold())


def _now() -> datetime:
    return datetime.now(ZoneInfo("Asia/Shanghai"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--backup", default="data/bagu/backup-before-dedupe.json")
    parser.add_argument("--report", default="data/bagu/duplicate-merge-report.json")
    args = parser.parse_args()
    mapper = PostgresBaguCardMapper(Settings())
    cards = mapper.all_cards(limit=5000)
    if args.apply:
        Path(args.backup).parent.mkdir(parents=True, exist_ok=True)
        Path(args.backup).write_text(json.dumps(
            {"cards": [card.model_dump(mode="json") for card in cards]},
            ensure_ascii=False, indent=2), encoding="utf-8")

    by_key = {}
    for card in cards:
        by_key.setdefault((card.technology, _norm(card.question)), []).append(card)
    results = []
    for technology, old_question, new_question in PAIRS:
        old_candidates = [card for card in by_key.get((technology, _norm(old_question)), [])
                          if not card.processing_version.startswith("lin-coding")]
        new_candidates = [card for card in by_key.get((technology, _norm(new_question)), [])
                          if card.processing_version.startswith("lin-coding")]
        if not old_candidates or not new_candidates:
            results.append({"pair": [old_question, new_question], "status": "not_found"})
            continue
        old, new = old_candidates[0], new_candidates[0]
        if old.card_id == new.card_id:
            results.append({"pair": [old_question, new_question], "status": "same_card"})
            continue
        if new.verification_status == "REJECTED":
            results.append({"pair": [old_question, new_question], "status": "already_merged",
                            "old_id": old.card_id, "new_id": new.card_id})
            continue
        results.append({
            "pair": [old_question, new_question], "status": "apply" if args.apply else "dry-run",
            "old_id": old.card_id, "new_id": new.card_id,
            "old_status": old.verification_status, "new_status": new.verification_status,
            "old_answer_len": len(old.reference_answer),
            "new_answer_len": len(new.reference_answer),
        })
        if not args.apply:
            continue

        # The old card keeps identity; the newer verified content becomes canonical.
        old.reference_answer = new.reference_answer
        old.answer_points = [point.model_copy(deep=True) for point in new.answer_points]
        old.evidence_refs = list(new.evidence_refs)
        old.technical_version = new.technical_version
        old.verification_status = "VERIFIED" if new.verification_status == "VERIFIED" else old.verification_status
        old.manual_edited = True
        old.updated_at = _now()
        previous_new = new.verification_status
        known = {(ref.file, ref.page, ref.section) for ref in old.source_refs}
        for ref in new.source_refs:
            key = (ref.file, ref.page, ref.section)
            if key not in known:
                old.source_refs.append(ref.model_copy(deep=True))
        mapper.upsert(old)
        mapper.add_review(BaguReviewRecord(
            review_id=f"{old.card_id}-dedupe-{uuid.uuid4().hex}",
            card_id=old.card_id, from_status="DRAFT", to_status=old.verification_status,
            reason=REASON, actor="duplicate_merge",
        ))

        new.verification_status = "REJECTED"
        new.manual_edited = True
        new.updated_at = _now()
        mapper.upsert(new)
        mapper.add_review(BaguReviewRecord(
            review_id=f"{new.card_id}-dedupe-{uuid.uuid4().hex}",
            card_id=new.card_id, from_status=previous_new,
            to_status="REJECTED",
            reason=f"duplicate_of:{old.card_id}", actor="duplicate_merge",
        ))

    report = {"mode": "apply" if args.apply else "dry-run", "results": results,
              "progress": mapper.progress()}
    Path(args.report).parent.mkdir(parents=True, exist_ok=True)
    Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
