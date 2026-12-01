"""Read-only aggregate statistics for the administrator dashboard."""

from datetime import date, datetime, timedelta
from typing import NamedTuple
from zoneinfo import ZoneInfo

from app.mapper.base_auth_mapper import BaseAuthMapper
from app.mapper.base_interview_experience_mapper import BaseInterviewExperienceMapper


def build_admin_dashboard(auth: BaseAuthMapper,
                          experiences: BaseInterviewExperienceMapper,
                          today: date | None = None) -> dict:
    """Combine daily database counts into totals and a 30-day chart series."""
    today = today or datetime.now(ZoneInfo("Asia/Shanghai")).date()
    registrations = auth.registration_counts_by_day()
    notes = experiences.experience_counts_by_day()
    days = [today - timedelta(days=offset) for offset in range(29, -1, -1)]
    series = [{
        "day": day,
        "label": day.strftime("%m/%d"),
        "users": registrations.get(day, 0),
        "public": notes.get(day, (0, 0))[0],
        "private": notes.get(day, (0, 0))[1],
    } for day in days]
    total_users = sum(registrations.values())
    total_public = sum(public for public, _ in notes.values())
    total_private = sum(private for _, private in notes.values())
    total_notes = total_public + total_private
    maximum = max((max(row["users"], row["public"] + row["private"]) for row in series), default=0)
    for row in series:
        row["user_height"] = round(100 * row["users"] / maximum) if maximum else 0
        row["public_height"] = round(100 * row["public"] / maximum) if maximum else 0
        row["private_height"] = round(100 * row["private"] / maximum) if maximum else 0
    return {
        "total_users": total_users,
        "total_notes": total_notes,
        "total_public": total_public,
        "total_private": total_private,
        "recent_users": sum(row["users"] for row in series),
        "recent_notes": sum(row["public"] + row["private"] for row in series),
        "public_percent": round(100 * total_public / total_notes) if total_notes else 0,
        "series": series,
        "today": today,
    }


def _axis_step(peak: int) -> int:
    required = max(1, (peak + 3) // 4)
    magnitude = 10 ** (len(str(required)) - 1)
    return next(step for step in (magnitude, 2 * magnitude, 5 * magnitude, 10 * magnitude)
                if step >= required)


class _NoteBand(NamedTuple):
    start: int
    end: int
    step: int
    bottom: int
    top: int


def _note_bands(totals: list[int], top: int, bottom: int) -> list[_NoteBand]:
    """Return visible value ranges and SVG bounds for the right axis."""
    nonzero = sorted({total for total in totals if total > 0})
    peak = nonzero[-1] if nonzero else 0
    gaps = [(low, high) for low, high in zip(nonzero, nonzero[1:]) if high >= 10 * low]
    if not gaps:
        step = _axis_step(peak)
        return [_NoteBand(0, 4 * step, step, bottom, top)]

    low, high = max(gaps, key=lambda gap: gap[1] - gap[0])
    low_step = _axis_step(low)
    low_end = ((low + low_step - 1) // low_step) * low_step
    high_magnitude = 10 ** (len(str(high)) - 1)
    high_start = ((high - 1) // high_magnitude) * high_magnitude or high_magnitude // 2
    high_step = max(high_magnitude // 2, _axis_step(peak - high_start))
    high_end = high_start + ((peak - high_start + high_step - 1) // high_step) * high_step
    midpoint = (top + bottom) // 2
    return [
        _NoteBand(0, low_end, low_step, bottom, midpoint + 14),
        _NoteBand(high_start, high_end, high_step, midpoint - 14, top),
    ]


def build_admin_trend(series: list[dict]) -> dict:
    """Project users linearly and stack notes within the visible right-axis ranges."""
    left, right, top, bottom = 46, 714, 33, 246
    plot_height = bottom - top
    day_width = (right - left) / max(1, len(series))
    user_step = _axis_step(max((row["users"] for row in series), default=0))
    user_scale = plot_height / (4 * user_step)
    totals = [row["public"] + row["private"] for row in series]
    bands = _note_bands(totals, top, bottom)
    note_ticks = []
    days = [{
        **row,
        "x": round(left + (index + 0.5) * day_width, 2),
        "hit_x": round(left + index * day_width, 2),
        "user_y": round(bottom - row["users"] * user_scale, 2),
        "note_bars": [],
        "note_y": bottom,
        "crosses_break": len(bands) == 2 and total > bands[0].end,
    } for index, (row, total) in enumerate(zip(series, totals))]
    for start, end, step, band_bottom, band_top in bands:
        scale = (band_bottom - band_top) / (end - start)
        note_ticks.extend({"value": value, "y": round(band_bottom - (value - start) * scale, 2)}
                          for value in range(start, end + 1, step))
        for row, total in zip(days, totals):
            for kind, low, high in (("public", 0, row["public"]), ("private", row["public"], total)):
                segment_start = max(start, low)
                segment_end = min(end, high)
                if segment_end > segment_start:
                    y = round(band_bottom - (segment_end - start) * scale, 2)
                    row["note_bars"].append({"kind": kind, "y": y,
                                             "height": round((segment_end - segment_start) * scale, 2)})
                    row["note_y"] = y
    axis_break = None
    if len(bands) == 2:
        lower, upper = bands
        axis_break = {"from": lower.end, "to": upper.start, "bottom": lower.top, "top": upper.bottom}
    return {
        "left": left, "right": right, "top": top, "bottom": bottom,
        "day_width": round(day_width, 2), "plot_height": plot_height, "days": days,
        "ticks": [{"y": top + plot_height * (4 - index) / 4,
                   "users": user_step * index} for index in range(5)],
        "note_ticks": note_ticks, "axis_break": axis_break,
    }
