"""Migrate resume and note objects in RustFS to the user-scoped layout.

Old keys:
    resumes/<YYYY>/<MM>/<resume_id>.pdf
    resume_info/<YYYY>/<MM>/<resume_id>.txt
    resume_images/<YYYY>/<MM>/<resume_id>/<image>.png
    resumes/<YYYY>/<MM>/<resume_id>/reviews/<review>.json
    schedule_note_images/<owner_hash>/<image>

New keys:
    users/<owner_hash>/resumes/<resume_id>/resume.pdf
    users/<owner_hash>/resumes/<resume_id>/resume.txt
    users/<owner_hash>/resumes/<resume_id>/images/<image>.png
    users/<owner_hash>/resumes/<resume_id>/reviews/<review>.json
    users/<owner_hash>/schedule-notes/<image>

Dry-run by default; --apply copies objects, verifies sizes and updates
interview_resumes.pdf_path / text_path / images per resume. Old objects are kept
unless --delete-old is passed. Rows whose old PDF is missing are skipped and
reported, never silently rewritten.
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import boto3
import psycopg
from botocore.exceptions import ClientError
from psycopg.rows import dict_row
from psycopg.types.json import Json

from app.core.config import Settings
from app.core.storage_keys import resume_bundle


def legacy_review_prefix(pdf_key: str) -> str:
    directory, _, name = pdf_key.rpartition("/")
    stem = name.rsplit(".", 1)[0]
    if directory.rpartition("/")[2] == stem:
        return f"{directory}/reviews"
    return f"{directory}/{stem}/reviews"


def target_pdf(owner_id: str, resume_id: str, old_key: str) -> str:
    suffix = Path(old_key).suffix or ".pdf"
    return f"{resume_bundle(owner_id, resume_id)}/resume{suffix}"


def target_text(owner_id: str, resume_id: str) -> str:
    return f"{resume_bundle(owner_id, resume_id)}/resume.txt"


def target_image(owner_id: str, resume_id: str, old_key: str) -> str:
    return f"{resume_bundle(owner_id, resume_id)}/images/{old_key.rsplit('/', 1)[-1]}"


def target_note(old_key: str) -> str:
    parts = old_key.split("/")
    if len(parts) < 3:
        raise ValueError(f"Unexpected note image key: {old_key}")
    return f"users/{parts[1]}/schedule-notes/{'/'.join(parts[2:])}"


def object_exists(client, bucket: str, key: str) -> bool:
    try:
        client.head_object(Bucket=bucket, Key=key)
        return True
    except ClientError as exc:
        code = str(exc.response.get("Error", {}).get("Code", ""))
        if code in {"404", "NoSuchKey", "NotFound"}:
            return False
        raise


def list_keys(client, bucket: str, prefix: str = "") -> list[str]:
    keys: list[str] = []
    token = None
    while True:
        kwargs: dict[str, Any] = {"Bucket": bucket, "Prefix": prefix, "MaxKeys": 1000}
        if token:
            kwargs["ContinuationToken"] = token
        page = client.list_objects_v2(**kwargs)
        keys.extend(item["Key"] for item in page.get("Contents", []))
        if not page.get("IsTruncated"):
            return keys
        token = page["NextContinuationToken"]


def build_plan(connection, client, bucket: str) -> tuple[list[dict], list[str], list[dict], list[dict]]:
    rows = connection.execute(
        "SELECT id, owner_id, pdf_path, text_path, images FROM interview_resumes "
        "WHERE pdf_path IS NOT NULL ORDER BY created_at"
    ).fetchall()
    plan: list[dict] = []
    already: list[str] = []
    skipped: list[dict] = []
    for row in rows:
        owner_id = row["owner_id"] or "local"
        if str(row["pdf_path"]).startswith("users/"):
            already.append(row["id"])
            continue
        if not object_exists(client, bucket, row["pdf_path"]):
            skipped.append({"resume_id": row["id"], "reason": "missing_pdf", "key": row["pdf_path"]})
            continue
        copies = [{"old": row["pdf_path"],
                   "new": target_pdf(owner_id, row["id"], row["pdf_path"]), "kind": "pdf"}]
        candidates: list[dict] = []
        if row["text_path"]:
            candidates.append({"old": row["text_path"],
                               "new": target_text(owner_id, row["id"]), "kind": "text"})
        for image in row["images"] or []:
            old = image.get("file_path")
            if old:
                candidates.append({"old": old,
                                   "new": target_image(owner_id, row["id"], old), "kind": "image"})
        for review_key in list_keys(client, bucket, legacy_review_prefix(row["pdf_path"])):
            candidates.append({
                "old": review_key,
                "new": f"{resume_bundle(owner_id, row['id'])}/reviews/"
                       f"{review_key.rsplit('/', 1)[-1]}",
                "kind": "review",
            })
        for candidate in candidates:
            if object_exists(client, bucket, candidate["old"]):
                copies.append(candidate)
            else:
                skipped.append({"resume_id": row["id"], "reason": f"missing_{candidate['kind']}",
                                "key": candidate["old"]})
        plan.append({"resume_id": row["id"], "owner_id": owner_id,
                     "old_pdf": row["pdf_path"], "copies": copies})
    notes = [{"old": key, "new": target_note(key), "kind": "note"}
             for key in list_keys(client, bucket, "schedule_note_images/")
             if object_exists(client, bucket, key)]
    return plan, already, notes, skipped


def copy_object(client, bucket: str, old: str, new: str, *, dry_run: bool) -> dict:
    source = client.head_object(Bucket=bucket, Key=old)
    size = source["ContentLength"]
    if dry_run:
        return {"old": old, "new": new, "size": size, "copied": False}
    client.copy_object(Bucket=bucket, Key=new,
                       CopySource={"Bucket": bucket, "Key": old}, MetadataDirective="COPY")
    target = client.head_object(Bucket=bucket, Key=new)
    if target["ContentLength"] != size:
        raise RuntimeError(f"size mismatch after copy: {old} -> {new}")
    return {"old": old, "new": new, "size": size, "copied": True}


def apply_plan(connection, client, bucket: str, plan: list[dict], notes: list[dict],
               *, dry_run: bool) -> dict:
    results: list[dict] = []
    failures = 0
    for item in plan:
        try:
            for copy in item["copies"]:
                copy_object(client, bucket, copy["old"], copy["new"], dry_run=dry_run)
        except Exception as exc:  # noqa: BLE001 - report the failing key and continue
            failures += 1
            print(f"FAIL resume={item['resume_id']}: {exc}", file=sys.stderr)
            results.append({"resume_id": item["resume_id"], "status": "failed", "error": str(exc)})
            continue
        if not dry_run:
            new_pdf = item["copies"][0]["new"]
            new_text = next((copy["new"] for copy in item["copies"] if copy["kind"] == "text"), None)
            image_map = {copy["old"]: copy["new"] for copy in item["copies"] if copy["kind"] == "image"}
            row = connection.execute("SELECT images FROM interview_resumes WHERE id = %s",
                                     (item["resume_id"],)).fetchone()
            images = []
            for image in row["images"] or []:
                updated = dict(image)
                if updated.get("file_path") in image_map:
                    updated["file_path"] = image_map[updated["file_path"]]
                images.append(updated)
            connection.execute(
                "UPDATE interview_resumes SET pdf_path = %s, text_path = %s, images = %s WHERE id = %s",
                (new_pdf, new_text, Json(images), item["resume_id"]),
            )
        results.append({"resume_id": item["resume_id"],
                        "status": "planned" if dry_run else "migrated",
                        "pdf": item["copies"][0]["new"], "copies": len(item["copies"])})
    for note in notes:
        try:
            copy_object(client, bucket, note["old"], note["new"], dry_run=dry_run)
        except Exception as exc:  # noqa: BLE001
            failures += 1
            print(f"FAIL note={note['old']}: {exc}", file=sys.stderr)
    if not dry_run:
        connection.commit()
    return {"results": results, "notes": len(notes), "failures": failures}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="执行复制与数据库更新（默认只预演）")
    parser.add_argument("--delete-old", action="store_true", help="迁移后删除旧对象（默认保留）")
    parser.add_argument("--report", default="", help="迁移报告路径")
    args = parser.parse_args(argv)
    settings = Settings()
    client = boto3.client(
        "s3", endpoint_url=settings.rustfs_endpoint_url,
        aws_access_key_id=settings.rustfs_access_key_id,
        aws_secret_access_key=settings.rustfs_secret_access_key,
        region_name=settings.rustfs_region_name,
    )
    bucket = settings.rustfs_bucket_name
    with psycopg.connect(settings.postgres_dsn, row_factory=dict_row) as connection:
        plan, already, notes, skipped = build_plan(connection, client, bucket)
        total = sum(len(item["copies"]) for item in plan) + len(notes)
        print(f"resumes to migrate: {len(plan)}, already migrated: {len(already)}, "
              f"skipped: {len(skipped)}, objects to copy: {total}, note images: {len(notes)}")
        for item in plan[:3]:
            print(f"  {item['resume_id']}: {item['copies'][0]['old']} -> {item['copies'][0]['new']}")
        outcome = apply_plan(connection, client, bucket, plan, notes, dry_run=not args.apply)
        report = {
            "created_at": datetime.now(timezone.utc).isoformat(),
            "dry_run": not args.apply,
            "bucket": bucket,
            "resumes": outcome["results"],
            "note_images": outcome["notes"],
            "skipped": skipped,
            "failures": outcome["failures"],
        }
        report_path = Path(args.report) if args.report else (
            Path("data") / f"storage-migration-{datetime.now():%Y%m%dT%H%M%S}.json")
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"report: {report_path} failures={outcome['failures']}")
        if args.delete_old and args.apply and not outcome["failures"]:
            deleted = 0
            for item in plan:
                for copy in item["copies"]:
                    client.delete_object(Bucket=bucket, Key=copy["old"])
                    deleted += 1
            for note in notes:
                client.delete_object(Bucket=bucket, Key=note["old"])
                deleted += 1
            print(f"deleted old objects: {deleted}")
        return 0 if outcome["failures"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
