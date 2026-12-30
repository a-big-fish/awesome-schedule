"""Static contracts for the full-height date/time picker and its timeline band."""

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


def test_clock_columns_expand_the_minute_grid_and_use_one_minute_snap():
    css = Path("app/static/css/style.css").read_text(encoding="utf-8")
    helper = Path("app/static/js/personal_time_band.js").read_text(encoding="utf-8")
    assert "grid-template-columns: minmax(0, 4fr) minmax(0, 6fr)" in css
    assert "const SNAP_MINUTES = 1;" in helper


def test_timeline_band_sits_above_event_blocks_with_edge_handles():
    css = Path("app/static/css/style.css").read_text(encoding="utf-8")
    script = Path("app/static/js/personal_time_picker.js").read_text(encoding="utf-8")
    assert ".personal-time-dialog.is-timeline" in css
    assert ".personal-timeline-events" in css
    assert ".personal-timeline-band" in css
    assert ".personal-band-handle" in css
    assert "z-index: 1" in css
    assert "z-index: 3" in css
    assert "dataset.timeBand" in script
    assert "dataset.bandHandle" in script
    assert "awesomeInterviewTimeBand" in script
    assert "awesomeInterviewCalendarData" in script


def test_band_body_drag_moves_the_band_and_shows_live_edge_times():
    css = Path("app/static/css/style.css").read_text(encoding="utf-8")
    script = Path("app/static/js/personal_time_picker.js").read_text(encoding="utf-8")
    helper = Path("app/static/js/personal_time_band.js").read_text(encoding="utf-8")
    # The band body is a drag handle with a move cursor; the edge handles stay on top.
    assert "cursor: move; pointer-events: auto" in css
    assert ".personal-timeline-band-time" in css
    assert "startBandDrag" in script
    assert "type: 'band'" in script
    assert "moveBand" in script
    # Start and end times sit at the band's top-right and bottom-right corners.
    assert "dataset.bandStartTime" in script
    assert "dataset.bandEndTime" in script
    assert "function moveBand" in helper
    assert "moveBand," in helper


def test_time_step_keeps_the_clock_grids_as_a_secondary_mode():
    script = Path("app/static/js/personal_time_picker.js").read_text(encoding="utf-8")
    assert "dataset.timeModeButton" in script
    assert "personal-timeline-card" in script
    assert "personal-clock-columns" in script
    assert "dataset.clockEdge" in script


def test_single_datetime_fields_keep_the_clock_mode_without_a_two_edge_band():
    script = Path("app/static/js/personal_time_picker.js").read_text(encoding="utf-8")
    assert "hasStartAndEnd" in script
    assert "singleField" in script
    assert "summaryView.singleField" in script


def test_base_loads_the_time_band_helper_before_the_picker():
    base = Path("app/templates/base.html").read_text(encoding="utf-8")
    assert base.index("personal_time_band.js") < base.index("personal_time_picker.js")
