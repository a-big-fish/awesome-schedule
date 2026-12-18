"""Verify the iOS fixtures and the PRD §8.2.1 sync request samples.

This is a Windows-friendly static check. It does not compile Swift; it checks
that the copied fixtures match the shared test fixtures, that the benchmark has
40 annotated cases, that the projection fixture has the expected shape, and
that the six PRD §8.2.1 request bodies match the deterministic UUID5 vector.

Usage:
    python ios/scripts/verify_fixtures.py
"""
from __future__ import annotations

import json
import re
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
IOS = ROOT / "ios"
FIXTURES = IOS / "Tests" / "AwesomeScheduleCoreTests" / "Fixtures"
PRD = ROOT / "docs" / "planning" / "PRD-4.0-iOS原生客户端首版适配-规划.md"
FIXTURE_NAMES = (
    "calendar_projection_v1.json",
    "schedule_nlp_benchmark.jsonl",
    "android_calendar_layout.json",
)


def main() -> int:
    problems: list[str] = []

    # 1. The iOS test bundle copies must match the shared fixtures.
    for name in FIXTURE_NAMES:
        source = ROOT / "tests" / "fixtures" / name
        target = FIXTURES / name
        if not target.exists():
            problems.append(f"missing iOS fixture: {target}")
        elif source.exists() and source.read_bytes() != target.read_bytes():
            problems.append(f"iOS fixture differs from tests/fixtures: {name}")

    # 2. The benchmark must contain 40 annotated cases with the expected keys.
    benchmark = FIXTURES / "schedule_nlp_benchmark.jsonl"
    if benchmark.exists():
        lines = [line for line in benchmark.read_text(encoding="utf-8").splitlines() if line.strip()]
        if len(lines) != 40:
            problems.append(f"benchmark has {len(lines)} cases, expected 40")
        for index, line in enumerate(lines, 1):
            case = json.loads(line)
            for key in ("text", "reference_time", "timezone", "status"):
                if key not in case:
                    problems.append(f"benchmark case {index} missing {key}")
            if case.get("status") == "success":
                data = case.get("data")
                if not isinstance(data, dict):
                    problems.append(f"benchmark case {index} success without data")
                else:
                    for key in ("title", "location", "start_time", "end_time", "all_day"):
                        if key not in data:
                            problems.append(f"benchmark case {index} data missing {key}")
            elif "error" not in case:
                problems.append(f"benchmark case {index} error case without error")
    else:
        problems.append(f"missing benchmark: {benchmark}")

    # 3. The projection fixture must have the expected shape.
    projection = FIXTURES / "calendar_projection_v1.json"
    if projection.exists():
        data = json.loads(projection.read_text(encoding="utf-8"))
        for key in ("now", "workday_start", "workday_end", "events", "days", "overdue"):
            if key not in data:
                problems.append(f"projection fixture missing {key}")
        for day, entries in data.get("days", {}).items():
            for entry in entries:
                if not isinstance(entry, list) or len(entry) != 4:
                    problems.append(f"projection day {day} entry is not [id,start,end,completed]: {entry}")
    else:
        problems.append(f"missing projection fixture: {projection}")

    # 4. The six PRD §8.2.1 request bodies and the UUID5 vector.
    if PRD.exists():
        text = PRD.read_text(encoding="utf-8")
        match = re.search(r"#### 8\.2\.1.*?~~~json\s*(\[.*?\])\s*~~~", text, re.S)
        if not match:
            problems.append("PRD §8.2.1 JSON block not found")
        else:
            bodies = json.loads(match.group(1))
            if len(bodies) != 6:
                problems.append(f"PRD §8.2.1 has {len(bodies)} bodies, expected 6")
            actions = [body.get("action") for body in bodies]
            if actions != ["create", "edit", "priority", "completion", "completion", "delete"]:
                problems.append(f"PRD §8.2.1 actions unexpected: {actions}")
            expected_id = str(
                uuid.uuid5(
                    uuid.NAMESPACE_URL,
                    "calendar:fixture:00000000-0000-4000-8000-000000000001",
                )
            )
            if expected_id != "fde6fc38-cfaa-53a0-9182-45b0d7f5f4e8":
                problems.append(f"UUID5 vector changed: {expected_id}")
            for body in bodies:
                if body.get("event_id") != expected_id:
                    problems.append(f"body {body.get('action')} event_id mismatch")
            create_event = bodies[0].get("event", {})
            for key in ("title", "type", "start_at", "end_at", "timezone"):
                if key not in create_event:
                    problems.append(f"create event missing {key}")
            if "event_type" in create_event:
                problems.append("create event must not include event_type")
            if bodies[1].get("base_event", {}).get("title") != "整理笔记":
                problems.append("edit base_event title mismatch")
            if bodies[1].get("event", {}).get("title") != "整理会议笔记":
                problems.append("edit event title mismatch")
            if bodies[2].get("priority") != 13 or bodies[2].get("priority_scale") != 20:
                problems.append("priority body mismatch")
            if bodies[3].get("completion_note") != "已整理":
                problems.append("completion note mismatch")
            if "completion_note" in bodies[4]:
                problems.append("restore body must omit completion_note")
    else:
        problems.append(f"PRD not found: {PRD}")

    if problems:
        for problem in problems:
            print(f"FAIL: {problem}")
        return 1
    print(
        "OK: fixtures match tests/fixtures, benchmark has 40 cases, "
        "projection fixture shape is valid, PRD §8.2.1 six bodies and UUID5 vector verified"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
