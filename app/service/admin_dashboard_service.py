"""Read-only aggregate statistics for the administrator dashboard."""

from datetime import date, datetime, timedelta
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


def build_admin_trend(series: list[dict]) -> dict:
    """Project the Web trend onto independent user and stacked note axes."""
    left, right, top, bottom = 46, 714, 33, 246
    plot_height = bottom - top
    day_width = (right - left) / max(1, len(series))
    user_step = _axis_step(max((row["users"] for row in series), default=0))
    note_step = _axis_step(max((row["public"] + row["private"] for row in series), default=0))
    user_scale, note_scale = plot_height / (4 * user_step), plot_height / (4 * note_step)
    days = []
    for index, row in enumerate(series):
        public_height = row["public"] * note_scale
        private_height = row["private"] * note_scale
        days.append({
            **row,
            "x": round(left + (index + 0.5) * day_width, 2),
            "hit_x": round(left + index * day_width, 2),
            "user_y": round(bottom - row["users"] * user_scale, 2),
            "public_y": round(bottom - public_height, 2),
            "public_bar": round(public_height, 2),
            "private_y": round(bottom - public_height - private_height, 2),
            "private_bar": round(private_height, 2),
        })
    return {
        "left": left, "right": right, "top": top, "bottom": bottom,
        "day_width": round(day_width, 2), "plot_height": plot_height, "days": days,
        "ticks": [{"y": top + plot_height * (4 - index) / 4,
                   "users": user_step * index, "notes": note_step * index} for index in range(5)],
    }
