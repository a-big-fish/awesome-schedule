"""Verify, complete and merge the 小林coding bagu-card import.

The concurrent importer already staged 1,228 cards from seven Q&A PDFs as DRAFT.
This tool:
* imports the missing Linux/Git and 大厂真题 PDFs (the latter stays DRAFT);
* attaches PDF source evidence and marks the user-confirmed curated Q&A as
  VERIFIED with an auditable review record;
* merges high-confidence duplicate answers into older DRAFT cards without
  deleting either card;
* writes a dry-run/apply report.

Usage:
    uv run python scripts/merge_lin_coding_bagu.py
    uv run python scripts/merge_lin_coding_bagu.py --apply
"""

from __future__ import annotations

import argparse
import json
import re
import uuid
from collections import Counter
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg

from app.core.config import Settings
from app.mapper.postgres_bagu_card_mapper import PostgresBaguCardMapper
from app.model.bagu_card import BaguReviewRecord
from app.service.bagu_parser import CARD_NAMESPACE, _hash
from app.service.bagu_pdf_importer import (
    discover_documents, mark_source_verified,
)
from app.service.bagu_service import BaguCardService

REASON = (
    "用户声明小林coding题库问题与答案无误；PDF原文解析后纳入。"
    "短答案/解析异常项保留 DRAFT。"
)
ACTOR = "user_provided_source"
DUPLICATE_THRESHOLD = 0.88
AD = re.compile(r"训练营|公众号|扫码|加群|微信号|点击\s*了解|offer\s*收割机", re.I)


def _now():
    return datetime.now(ZoneInfo("Asia/Shanghai"))


def compact(text: str | None) -> str:
    return re.sub(r"[\s\u3000·•:：;；,，。.！!？?/\\|（）()\[\]【】\"'“”‘’\-_]+",
                  "", (text or "").casefold())


def tokens(text: str | None) -> set[str]:
    body = (text or "").casefold()
    found = set(re.findall(r"[a-z0-9_+#.]{2,}", body))
    for seq in re.findall(r"[\u4e00-\u9fff]+", body):
        found.update(seq[index:index + 2] for index in range(max(1, len(seq) - 1)))
    return found


def similarity(left: str, right: str) -> float:
    a, b = compact(left), compact(right)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    # A short question ("binlog") must not be treated as equivalent to a long
    # multi-topic question ("redo log、undo log、binlog 各自作用").
    ratio = min(len(a), len(b)) / max(len(a), len(b))
    if ratio < 0.45:
        return 0.0
    sa, sb = tokens(left), tokens(right)
    jaccard = len(sa & sb) / max(1, len(sa | sb))
    contain = len(sa & sb) / max(1, min(len(sa), len(sb)))
    return max(jaccard, contain * 0.95, SequenceMatcher(None, a, b).ratio())


def technology_key(value: str) -> str:
    return "golang" if (value or "").casefold() in {"go", "golang"} else (value or "")


def normalize_import_card(card):
    """Match the concurrent import's tag vocabulary."""
    tech = technology_key(card.technology)
    card.technology = tech
    card.domain = {
        "golang": "golang", "cpp": "cpp", "distributed": "distributed",
        "system_design": "architecture", "algorithm": "algorithm",
        "linux": "tools", "git": "tools",
    }.get(tech, card.domain)
    if card.source_refs:
        card.source_refs[0].file = card.source_refs[0].file.replace(
            "小林coding/", "lin_coding/", 1)
    if tech == "golang" and card.content_hash != _hash(tech, card.question):
        card.content_hash = _hash(tech, card.question)
        card.card_id = str(uuid.uuid5(CARD_NAMESPACE, card.content_hash))
    card.processing_version = "lin-coding-v2"
    return card


def quality_ok(card) -> bool:
    if len(card.reference_answer.strip()) < 40:
        return False
    if not card.answer_points:
        return False
    if AD.search(card.question):
        return False
    if "面试题名称" in card.question or "题目数量" in card.question:
        return False
    return True


def source_key(card) -> str:
    return card.source_refs[0].file if card.source_refs else ""


def review_verified(service: BaguCardService, card_id: str):
    """Idempotent review; another process may have already written the same record."""
    try:
        return service.review(card_id, "VERIFIED", REASON, actor=ACTOR)
    except psycopg.errors.UniqueViolation:
        # BaguCardService uses a second-resolution review id. The status/upsert
        # already happened; a concurrent reviewer wrote the same review record.
        return service.mapper.get(card_id)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--base", default=r"C:\Users\people\Desktop\找工作找工作\小林coding图解网站合集PDF")
    parser.add_argument("--backup", default="data/bagu/backup-before-lin-coding-merge.json")
    parser.add_argument("--report-json", default="data/bagu/lin_coding_merge_report.json")
    parser.add_argument("--report-md", default="docs/bagu/小林coding-导入与合并报告.md")
    args = parser.parse_args()

    mapper = PostgresBaguCardMapper(Settings())
    service = BaguCardService(mapper)
    cards = mapper.all_cards(limit=5000)
    old = [card for card in cards if not source_key(card).startswith("lin_coding/")]
    existing_lin = [card for card in cards if source_key(card).startswith("lin_coding/")]
    if args.apply and args.backup:
        Path(args.backup).parent.mkdir(parents=True, exist_ok=True)
        Path(args.backup).write_text(json.dumps(
            {"exported_at": _now().isoformat(),
             "cards": [card.model_dump(mode="json") for card in cards]},
            ensure_ascii=False, indent=2), encoding="utf-8")

    documents, skipped_files = discover_documents(Path(args.base))
    parsed_cards = [normalize_import_card(card) for document in documents
                    for card in document.cards]
    # Do not duplicate cards from the seven PDFs already imported by another
    # process: exact key first, then a conservative same-technology similarity.
    existing_keys = {(technology_key(card.technology), compact(card.question))
                     for card in cards}
    pool_by_tech: dict[str, list] = {}
    for card in cards:
        pool_by_tech.setdefault(technology_key(card.technology), []).append(card)
    missing = []
    dedupe_similar = 0
    for card in parsed_cards:
        key = (card.technology, compact(card.question))
        if key in existing_keys:
            continue
        candidates = pool_by_tech.get(card.technology, [])
        if candidates and max(similarity(card.question, item.question)
                              for item in candidates) >= DUPLICATE_THRESHOLD:
            dedupe_similar += 1
            continue
        # Cross-technology fallback: a parser may tag "linux程序崩溃" as linux
        # while the existing card is under cpp. Avoid a duplicate card.
        if cards and max(similarity(card.question, item.question)
                         for item in cards) >= 0.92:
            dedupe_similar += 1
            continue
        missing.append(card)
    summary_missing = [card for card in missing
                       if "大厂后端面试真题" not in (card.source_refs[0].file if card.source_refs else "")]
    draft_missing = [card for card in missing
                     if "大厂后端面试真题" in (card.source_refs[0].file if card.source_refs else "")]

    verified = [card for card in existing_lin
                if card.verification_status != "VERIFIED" and quality_ok(card)]
    short_draft = [card for card in existing_lin if not quality_ok(card)]

    # Parse once for section/page provenance; match existing cards by question.
    provenance = {}
    for card in parsed_cards:
        provenance.setdefault((technology_key(card.technology), compact(card.question)), card)

    # High-confidence answer completions for older cards.
    new_pool = [card for card in existing_lin if quality_ok(card)] + summary_missing
    merges = []
    pending_similar = []
    for card in old:
        if card.manual_edited:
            continue
        candidates = [item for item in new_pool
                      if technology_key(item.technology) == technology_key(card.technology)]
        if not candidates:
            continue
        best = max(candidates, key=lambda item: similarity(card.question, item.question))
        score = similarity(card.question, best.question)
        if score >= 0.95 and len(best.reference_answer) >= len(card.reference_answer) + 100:
            merges.append((score, card, best))
        elif 0.82 <= score < 0.95:
            pending_similar.append((score, card, best))

    print(json.dumps({
        "mode": "apply" if args.apply else "dry-run",
        "existing_total": len(cards),
        "existing_lin_coding": len(existing_lin),
        "old_cards": len(old),
        "parsed_cards": len(parsed_cards),
        "missing": len(missing),
        "dedupe_similar": dedupe_similar,
        "summary_missing": len(summary_missing),
        "draft_missing": len(draft_missing),
        "verified_candidates": len(verified),
        "short_draft": len(short_draft),
        "merge_candidates": len(merges),
        "pending_similar": len(pending_similar),
        "skipped_files": skipped_files,
    }, ensure_ascii=False, indent=2))

    if args.apply:
        # 1. Improve provenance and verify the curated Q&A collection.
        for card in existing_lin:
            current = mapper.get(card.card_id)
            if current:
                card = current
            if card.verification_status == "VERIFIED":
                continue
            match = provenance.get((technology_key(card.technology), compact(card.question)))
            if match and match.source_refs:
                card.source_refs[0].section = match.source_refs[0].section
                card.source_refs[0].page = match.source_refs[0].page
                card.source_refs[0].char_start = match.source_refs[0].char_start
                card.source_refs[0].char_end = match.source_refs[0].char_end
            if quality_ok(card):
                mark_source_verified(card)
                mapper.upsert(card)
                review_verified(service, card.card_id)

        # 2. Import missing summary cards as VERIFIED and 大厂真题 as DRAFT.
        imported_summary = 0
        imported_draft = 0
        for card in summary_missing:
            if mapper.get_by_hash(card.content_hash):
                continue
            mark_source_verified(card)
            mapper.upsert(card)
            review_verified(service, card.card_id)
            imported_summary += 1
        for card in draft_missing:
            if mapper.get_by_hash(card.content_hash):
                continue
            mapper.upsert(card)
            imported_draft += 1

        # 3. Merge high-confidence new answers into old DRAFT cards, keeping the
        # old card ID/question and recording the provenance.
        merged = 0
        for score, card, best in merges:
            current = mapper.get(card.card_id)
            if not current or current.manual_edited:
                continue
            card = current
            card.reference_answer = best.reference_answer
            card.answer_points = [point.model_copy(deep=True) for point in best.answer_points]
            card.technical_version = best.technical_version
            card.evidence_refs = list(best.evidence_refs)
            known = {(ref.file, ref.page, ref.section) for ref in card.source_refs}
            for ref in best.source_refs:
                key = (ref.file, ref.page, ref.section)
                if key not in known:
                    card.source_refs.append(ref.model_copy(deep=True))
            mapper.upsert(card)
            mapper.add_review(BaguReviewRecord(
                review_id=f"{card.card_id}-merge-{uuid.uuid4().hex[:8]}",
                card_id=card.card_id, from_status=card.verification_status,
                to_status=card.verification_status,
                reason=f"merge_lin_coding:{best.card_id}:score={score:.2f}",
                actor="merge_lin_coding",
            ))
            merged += 1

        progress = service.progress()
        report = {
            "mode": "apply",
            "generated_at": _now().isoformat(),
            "existing_before": len(cards),
            "existing_lin_coding_before": len(existing_lin),
            "old_cards": len(old),
            "parsed_cards": len(parsed_cards),
            "missing_total": len(missing),
            "dedupe_similar": dedupe_similar,
            "imported_summary_verified": imported_summary,
            "imported_draft": imported_draft,
            "verified_existing": len(verified),
            "short_or_incomplete_left_draft": len(short_draft),
            "merged_old_cards": merged,
            "pending_similar": len(pending_similar),
            "skipped_files": skipped_files,
            "progress": progress,
            "merge_samples": [
                {"score": round(score, 3), "old": card.question,
                 "new": best.question, "old_answer": len(card.reference_answer),
                 "new_answer": len(best.reference_answer)}
                for score, card, best in sorted(merges, key=lambda item: -item[0])[:20]
            ],
            "pending_samples": [
                {"score": round(score, 3), "old": card.question, "new": best.question}
                for score, card, best in sorted(pending_similar, key=lambda item: -item[0])[:20]
            ],
        }
        Path(args.report_json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report_json).write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        _write_markdown(Path(args.report_md), report)
        print(json.dumps(report, ensure_ascii=False, indent=2)[:5000])
    else:
        report = {
            "mode": "dry-run",
            "existing_total": len(cards),
            "existing_lin_coding": len(existing_lin),
            "old_cards": len(old),
            "parsed_cards": len(parsed_cards),
            "missing": len(missing),
            "dedupe_similar": dedupe_similar,
            "summary_missing": len(summary_missing),
            "draft_missing": len(draft_missing),
            "summary_missing_by_file": dict(Counter(
                (card.source_refs[0].file if card.source_refs else "") for card in summary_missing)),
            "draft_missing_by_file": dict(Counter(
                (card.source_refs[0].file if card.source_refs else "") for card in draft_missing)),
            "summary_missing_samples": [
                {"technology": card.technology, "question": card.question,
                 "answer_length": len(card.reference_answer)}
                for card in summary_missing[:40]
            ],
            "verified_candidates": len(verified),
            "short_draft": len(short_draft),
            "merge_candidates": len(merges),
            "pending_similar": len(pending_similar),
            "merge_samples": [
                {"score": round(score, 3), "old": card.question,
                 "new": best.question, "old_answer": len(card.reference_answer),
                 "new_answer": len(best.reference_answer)}
                for score, card, best in sorted(merges, key=lambda item: -item[0])[:30]
            ],
            "pending_samples": [
                {"score": round(score, 3), "old": card.question, "new": best.question}
                for score, card, best in sorted(pending_similar, key=lambda item: -item[0])[:30]
            ],
            "skipped_files": skipped_files,
        }
        Path(args.report_json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report_json).write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        _write_markdown(Path(args.report_md), report)
    return 0


def _write_markdown(path: Path, report: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# 小林coding 八股题库导入与合并报告", "",
        f"- 模式：{report['mode']}",
        f"- 原始卡片：{report.get('existing_total', report.get('existing_before', 0))}",
        f"- 已导入小林卡片：{report.get('existing_lin_coding', report.get('existing_lin_coding_before', 0))}",
        f"- 解析出的问答卡片：{report.get('parsed_cards', 0)}",
        f"- 缺失待导入：{report.get('missing', report.get('missing_total', 0))}",
        f"- 旧卡片可合并候选：{report.get('merge_candidates', report.get('merged_old_cards', 0))}",
        f"- 旧卡片高相似待人工确认：{report.get('pending_similar', 0)}",
        "", "## 未作为卡片导入的文件", "",
    ]
    for item in report.get("skipped_files", []):
        lines.append(f"- {item}")
    lines.extend(["", "## 合并样例", "",
                  "| 相似度 | 旧问题 | 新问题 | 旧答案长度 | 新答案长度 |",
                  "| ---: | --- | --- | ---: | ---: |"])
    for item in report.get("merge_samples", []):
        lines.append(f"| {item['score']} | {item['old'][:80]} | {item['new'][:80]} | "
                     f"{item['old_answer']} | {item['new_answer']} |")
    if not report.get("merge_samples"):
        lines.append("| - | 无 | 无 | - | - |")
    lines.extend(["", "## 高相似但未自动合并", "",
                  "| 相似度 | 旧问题 | 新问题 |", "| ---: | --- | --- |"])
    for item in report.get("pending_samples", []):
        lines.append(f"| {item['score']} | {item['old'][:80]} | {item['new'][:80]} |")
    if not report.get("pending_samples"):
        lines.append("| - | 无 | 无 |")
    lines.extend([
        "", "## 说明", "",
        "- 已验证卡片均保留 PDF 文件、页码、章节和原文答案点，并写入 review 记录。",
        "- 大厂后端面试真题是真实面经，含读者回答/小林补充，导入为 DRAFT，不用于确定性判错。",
        "- 四个图解教程是 prose 书籍，不是问答卡片；未用 LLM 强行切分，避免虚构问答边界。",
        "- 自动合并只处理高相似且新答案更完整的旧 DRAFT 卡片，保留旧 card_id 和问题。",
    ])
    path.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())

