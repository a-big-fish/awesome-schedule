"""Evaluate manually annotated JSONL examples without sending text externally."""
import argparse
import json
import sys
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter

from app.service.schedule_nlp import parse

DEFAULT_CASES = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "schedule_nlp_benchmark.jsonl"


def _ratio(numerator: int, denominator: int) -> dict:
    return {"correct": numerator, "total": denominator,
            "rate": round(numerator / denominator, 4) if denominator else None}


def evaluate(cases: list[dict], repeats: int = 10) -> dict:
    """Score data fields separately and measure warmed local runtime."""
    expected_positive = accepted = covered = joint = time_ok = title_ok = location_ok = 0
    ambiguous = false_ambiguous = false_accepts = 0
    measured: list[tuple[dict, datetime]] = []
    mismatches = []
    for case in cases:
        reference = datetime.fromisoformat(case["reference_time"])
        result = parse(case["text"], reference, case["timezone"], case.get("custom_locations", ()))
        measured.append((case, reference))
        expected = case["data"]
        data = result.data
        expected_positive += expected is not None
        accepted += data is not None
        covered += expected is not None and data is not None
        uncertain = case["status"] == "ambiguous" or case.get("error") in {"vague_date", "vague_location", "vague_time"}
        ambiguous += uncertain
        false_ambiguous += uncertain and data is not None
        false_accepts += expected is None and data is not None
        if data is None or expected is None:
            if case["status"] != result.status or (case.get("error") and result.errors and
                                                   case["error"] != result.errors[0].code):
                mismatches.append({"text": case["text"], "expected": case["status"], "actual": result.status})
            continue
        title = data.title == expected["title"]
        place = data.location == expected["location"]
        clock = (data.start_time.isoformat(), data.end_time.isoformat(), data.all_day) == (
            expected["start_time"], expected["end_time"], expected["all_day"],
        )
        title_ok += title
        location_ok += place
        time_ok += clock
        joint += title and place and clock
        if not (title and place and clock):
            mismatches.append({"text": case["text"], "title_ok": title, "location_ok": place, "time_ok": clock})
    elapsed = []
    for _ in range(repeats):
        for case, reference in measured:
            started = perf_counter()
            parse(case["text"], reference, case["timezone"], case.get("custom_locations", ()))
            elapsed.append((perf_counter() - started) * 1000)
    return {
        "examples": len(cases), "warm_samples": len(elapsed),
        "joint_accuracy": _ratio(joint, expected_positive),
        "time_accuracy": _ratio(time_ok, expected_positive),
        "location_exact": _ratio(location_ok, expected_positive),
        "title_exact": _ratio(title_ok, expected_positive),
        "accepted_precision": _ratio(joint, accepted),
        "clear_schedule_coverage": _ratio(covered, expected_positive),
        "ambiguous_false_acceptance": _ratio(false_ambiguous, ambiguous),
        "all_rejected_false_acceptance": _ratio(false_accepts, len(cases) - expected_positive),
        "warm_p50_ms": round(median(elapsed), 3),
        "warm_p95_ms": round(quantiles(elapsed, n=20, method="inclusive")[18] if len(elapsed) > 1 else elapsed[0], 3),
        "mismatches": mismatches,
    }


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    cli.add_argument("--repeats", type=int, default=10)
    cli.add_argument("--output", type=Path)
    options = cli.parse_args()
    cases = [json.loads(line) for line in options.cases.read_text(encoding="utf-8").splitlines() if line.strip()]
    if options.repeats < 1 or not cases:
        cli.error("A non-empty benchmark and a positive repeat count are required.")
    with redirect_stdout(sys.stderr):
        result = evaluate(cases, options.repeats)
    report = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if options.output:
        options.output.write_text(report, encoding="utf-8")
    print(report, end="")


if __name__ == "__main__":
    main()
