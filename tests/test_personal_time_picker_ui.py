"""Static contract for the full-height date/time picker."""

from pathlib import Path


def test_clock_step_shows_all_hours_and_minutes_without_inner_scroll():
    css = Path("app/static/css/style.css").read_text(encoding="utf-8")
    script = Path("app/static/js/personal_time_picker.js").read_text(encoding="utf-8")
    assert '[data-kind="hour"]' in css
    assert '[data-kind="minute"]' in css
    assert "max-height: none" in css
    assert "grid-template-columns: repeat(6" in css
    assert "grid.dataset.kind = kind" in script
    assert "is-clock" in script
