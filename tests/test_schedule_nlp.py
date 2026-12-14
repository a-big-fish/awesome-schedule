"""Fixed, independently annotated schedule examples and parser invariants."""
import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from app.service.schedule_nlp import Config, EntityHint, Span, parse


FIXTURE = Path(__file__).parent / "fixtures" / "schedule_nlp_benchmark.jsonl"
CASES = [json.loads(line) for line in FIXTURE.read_text(encoding="utf-8").splitlines()]
REFERENCE = datetime.fromisoformat("2026-12-02T10:30:00+08:00")


@pytest.mark.parametrize("sample", CASES, ids=[str(index) for index in range(1, len(CASES) + 1)])
def test_annotated_schedule_data_and_spans(sample):
    result = parse(sample["text"], datetime.fromisoformat(sample["reference_time"]), sample["timezone"],
                   sample.get("custom_locations", ()))
    assert result.status == sample["status"]
    if not result.data:
        assert result.errors[0].code == sample["error"]
        return
    expected = sample["data"]
    assert (result.data.title, result.data.location, result.data.start_time.isoformat(),
            result.data.end_time.isoformat(), result.data.all_day) == tuple(expected.values())
    actual = {(item.entity_type, item.start_offset, item.end_offset, item.raw_text) for item in result.entities}
    for item in sample["entities"]:
        assert (item["entity_type"], item["start_offset"], item["end_offset"], item["raw_text"]) in actual


def test_unicode_corrections_are_local_and_keep_original_offsets():
    text = "📌下午吧点去吧台用餐"
    result = parse(text, REFERENCE)
    assert result.data is not None
    [fix] = result.corrections
    assert text[fix.start_offset:fix.end_offset] == fix.original == "吧"
    assert fix.replacement == "八"
    assert result.data.location == "吧台"
    for entity in result.entities:
        assert entity.raw_text == text[entity.start_offset:entity.end_offset]


def test_clock_policy_default_duration_and_explicit_time_overrides():
    config = Config(clock_policy="pm", default_duration=timedelta(minutes=90))
    ranged = parse("七点到八点开会", REFERENCE, config=config).data
    assert ranged is not None and (ranged.start_time.hour, ranged.end_time.hour) == (19, 20)
    single = parse("七点开会", REFERENCE, config=config)
    assert single.data is not None and single.data.end_inferred
    assert single.data.end_time - single.data.start_time == timedelta(minutes=90)
    assert {item.code for item in single.warnings} >= {"end_inferred"}
    explicit = parse("上午十一点到一点开会", REFERENCE, config=Config(allow_noon_rollover=False))
    assert explicit.status == "rejected"


@pytest.mark.parametrize(("text", "reference", "expected"), [
    ("过会儿1点开会", "2026-12-03T09:00:00+08:00", "2026-12-03T13:00:00+08:00"),
    ("过一会儿10点开会", "2026-12-03T09:00:00+08:00", "2026-12-03T10:00:00+08:00"),
    ("等会儿一点开会", "2026-12-03T23:00:00+08:00", "2026-12-04T01:00:00+08:00"),
    ("待会儿12点开会", "2026-12-03T09:00:00+08:00", "2026-12-03T12:00:00+08:00"),
])
def test_soon_with_spoken_clock_uses_next_matching_time(text, reference, expected):
    result = parse(text, datetime.fromisoformat(reference))
    assert result.data is not None and result.data.start_time.isoformat() == expected
    assert result.data.title == "开会"
    assert "nearest_clock" in {warning.code for warning in result.warnings}


def test_soon_without_a_clock_requests_confirmation():
    result = parse("等会儿开会", REFERENCE)
    assert result.status == "ambiguous"
    assert result.errors[0].code == "vague_time"


def test_this_week_every_day_is_a_multi_day_task():
    result = parse("这周每天都使用claude润色开题报告", datetime.fromisoformat("2026-12-09T10:00:00+08:00"))
    assert result.status == "success"
    assert result.data is not None
    assert result.data.title == "使用claude润色开题报告"
    assert result.data.start_time.isoformat() == "2026-12-07T00:00:00+08:00"
    assert result.data.end_time.isoformat() == "2026-12-14T00:00:00+08:00"
    assert result.data.all_day is True
    assert "long_task" in {warning.code for warning in result.warnings}


def test_this_week_every_day_with_a_time_is_one_long_task():
    result = parse("这周每天19点到20点开会", datetime.fromisoformat("2026-12-09T10:00:00+08:00"))
    assert result.status == "success"
    assert result.data is not None
    assert result.data.start_time.isoformat() == "2026-12-07T19:00:00+08:00"
    assert result.data.end_time.isoformat() == "2026-12-13T20:00:00+08:00"


@pytest.mark.parametrize("text, code", [
    ("2026年3月8日02:30开会", "invalid_local_clock"),
    ("2026年11月1日01:30开会", "ambiguous_local_clock"),
])
def test_dst_cross_checks_wall_clock(text, code):
    result = parse(text, REFERENCE, "America/New_York")
    assert result.data is None and result.errors[0].code == code


def test_place_scores_have_no_duplicate_features_and_conflict_is_structured():
    combined = parse("下午三点在天府三街十二楼会议室AB开会", REFERENCE)
    candidate = next(item for item in combined.entities if item.entity_type == "location")
    assert len(candidate.features) == len(set(candidate.features))
    assert len(candidate.sources) == len(set(candidate.sources))
    assert candidate.score == sum(Config().weights[name] for name in candidate.features)
    assert candidate.normalized_value == "天府三街十二楼会议室AB"
    clash = parse("下午三点开会，地点是望京，地址是中关村", REFERENCE)
    assert clash.status == "ambiguous" and clash.errors[0].code == "ambiguous_location"
    assert {item.normalized_value for item in clash.candidates if not item.rejected} >= {"望京", "中关村"}


def test_encoder_seam_accepts_hints_without_delegating_time_validation():
    class Extractor:
        def extract(self, text, reference):
            return (EntityHint("time", Span(0, 5), "synthetic_encoder"),)

    result = parse("下午三点开会", REFERENCE, extractor=Extractor())
    assert result.status == "success"
    assert "synthetic_encoder" in result.entities[0].sources


def test_range_around_verb_and_title_around_time():
    around_verb = parse("12/20下午三点开会到四点", REFERENCE).data
    assert around_verb is not None and around_verb.title == "开会"
    assert (around_verb.start_time.day, around_verb.start_time.hour, around_verb.end_time.hour) == (20, 15, 16)
    around_time = parse("和张三今天下午三点讨论项目", REFERENCE)
    assert around_time.data is not None and around_time.data.title == "和张三讨论项目"
    assert [item.raw_text for item in around_time.entities if item.entity_type == "title"] == ["和张三", "讨论项目"]
    filler = parse("明天下午三点到四点需要在天府三街十二楼会议室AB开会", REFERENCE).data
    assert filler is not None and filler.title == "开会"


@pytest.mark.parametrize("phrase,first,last", [
    ("明后天", 3, 4), ("明天后天", 3, 4), ("这两天", 2, 3), ("这周", 2, 6),
])
def test_spoken_task_ranges(phrase, first, last):
    from datetime import time
    title = "看一下额度能不能上调一点"
    result = parse(phrase + title, REFERENCE, config=Config(workday_start=time(9, 30), workday_end=time(17)))
    assert result.status == "success" and result.data.title == title
    assert result.data.start_time == REFERENCE.replace(day=first, hour=9)
    assert result.data.end_time == REFERENCE.replace(day=last, hour=17, minute=0)
    assert not result.data.all_day
