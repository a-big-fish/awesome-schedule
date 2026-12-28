"""Personal account display settings and daily task statistics."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool

from app.controller.page_controller import templates
from app.core.dependencies import get_personal_schedule_service
from app.service.personal_schedule_service import PersonalScheduleService


router = APIRouter(prefix="/my-schedule/profile", tags=["account-profile"])

STATS_DAYS_DEFAULT = 30
STATS_DAYS_MIN = 1
STATS_DAYS_MAX = 90
STATS_RANGE_OPTIONS = (7, 30, 90)
STATS_SERIES = (
    ("completed", "完成"),
    ("unfinished", "未完成"),
    ("expired", "过期未完成"),
    ("created", "新建"),
)
STATS_CHART_WIDTH = 720
STATS_CHART_HEIGHT = 260
STATS_CHART_PADDING = {"left": 44, "right": 16, "top": 16, "bottom": 34}


def _field(value, key: str, default=None):
    """Read a stats field from either a mapping or an object."""
    if isinstance(value, dict):
        return value.get(key, default)
    return getattr(value, key, default)


def _clamp_stats_days(days: int) -> int:
    return max(STATS_DAYS_MIN, min(STATS_DAYS_MAX, days))


def _form_stats_days(form) -> int:
    try:
        return _clamp_stats_days(int(str(form.get("stats_days", STATS_DAYS_DEFAULT))))
    except (TypeError, ValueError):
        return STATS_DAYS_DEFAULT


def _axis_scale(max_value: int) -> tuple[int, list[int]]:
    """Pick a small integer y-axis that covers ``max_value`` with at most six ticks."""
    if max_value <= 0:
        return 1, [0, 1]
    raw = max_value / 5
    magnitude = 1
    while magnitude * 10 <= raw:
        magnitude *= 10
    step = next(factor * magnitude for factor in (1, 2, 5, 10) if factor * magnitude >= raw)
    axis_max = step * -(-max_value // step)
    return axis_max, list(range(0, axis_max + 1, step))


def _build_stats_chart(stats) -> dict:
    """Project the daily stats contract into SVG geometry for the template."""
    days = list(_field(stats, "days", []) or [])
    totals = _field(stats, "totals", {}) or {}
    stats_range = _field(stats, "range", {}) or {}
    timezone = _field(stats, "timezone", "Asia/Shanghai") or "Asia/Shanghai"
    plot_left = STATS_CHART_PADDING["left"]
    plot_right = STATS_CHART_WIDTH - STATS_CHART_PADDING["right"]
    plot_top = STATS_CHART_PADDING["top"]
    plot_bottom = STATS_CHART_HEIGHT - STATS_CHART_PADDING["bottom"]
    plot_width = plot_right - plot_left
    plot_height = plot_bottom - plot_top
    count = len(days)
    values_by_key = {
        key: [int(_field(day, key, 0) or 0) for day in days]
        for key, _ in STATS_SERIES
    }
    max_value = max((value for values in values_by_key.values() for value in values), default=0)
    axis_max, ticks = _axis_scale(max_value)

    def x_at(index: int) -> float:
        if count <= 1:
            return plot_left + plot_width / 2
        return plot_left + plot_width * index / (count - 1)

    def y_at(value: int) -> float:
        return plot_top + plot_height * (1 - value / axis_max)

    series = []
    for key, label in STATS_SERIES:
        values = values_by_key[key]
        points = [
            {"x": round(x_at(index), 2), "y": round(y_at(value), 2), "value": value}
            for index, value in enumerate(values)
        ]
        path = " ".join(
            f"{'M' if index == 0 else 'L'}{point['x']} {point['y']}"
            for index, point in enumerate(points)
        )
        total = _field(totals, key, None)
        series.append({
            "key": key,
            "label": label,
            "tone": key,
            "values": values,
            "points": points,
            "path": path,
            "total": int(total) if total is not None else sum(values),
        })

    if count <= 7:
        label_indices = list(range(count))
    else:
        label_indices = sorted({round(index * (count - 1) / 6) for index in range(7)})
    x_labels = [
        {"x": round(x_at(index), 2), "text": str(_field(days[index], "date", ""))[5:]}
        for index in label_indices
    ]
    y_ticks = [{"value": tick, "y": round(y_at(tick), 2)} for tick in ticks]
    return {
        "width": STATS_CHART_WIDTH,
        "height": STATS_CHART_HEIGHT,
        "plot_left": plot_left,
        "plot_right": plot_right,
        "plot_top": plot_top,
        "plot_bottom": plot_bottom,
        "series": series,
        "x_labels": x_labels,
        "y_ticks": y_ticks,
        "has_data": count > 0,
        "all_zero": max_value == 0,
        "show_points": count <= 7,
        "range": {
            "start": _field(stats_range, "start", "") or "",
            "end": _field(stats_range, "end", "") or "",
            "days": _field(stats_range, "days", count) or count,
        },
        "timezone": timezone,
        "day_count": count,
    }


def _profile_context(request: Request, stats, *, saved: bool, error: str,
                     stats_days: int, **extra) -> dict:
    days = _clamp_stats_days(stats_days)
    return {
        "user": request.state.user,
        "saved": saved,
        "error": error,
        "stats_days": days,
        "stats_range_options": STATS_RANGE_OPTIONS,
        "stats_chart": _build_stats_chart(stats),
        **extra,
    }


@router.get("", response_class=HTMLResponse)
def profile_page(
    request: Request,
    saved: bool = False,
    section: str = "basic",
    stats_days: int = STATS_DAYS_DEFAULT,
    service: PersonalScheduleService = Depends(get_personal_schedule_service),
):
    """Render settings and honor links created for the former model page."""
    if section == "models":
        return RedirectResponse("/my-schedule/profile#resume-models", status_code=302)
    days = _clamp_stats_days(stats_days)
    return templates.TemplateResponse(request, "account_profile.html", _profile_context(
        request, service.daily_stats(days), saved=saved, error="", stats_days=days,
    ))


@router.post("", response_class=HTMLResponse)
async def update_profile(
    request: Request,
    service: PersonalScheduleService = Depends(get_personal_schedule_service),
):
    form = await request.form()
    try:
        await run_in_threadpool(request.app.state.auth_service.update_preferences,
            request.state.user.id, str(form.get("display_name", "")),
            str(form.get("workday_start", request.state.user.workday_start)),
            str(form.get("workday_end", request.state.user.workday_end)),
        )
    except ValueError as exc:
        days = _form_stats_days(form)
        stats = await run_in_threadpool(service.daily_stats, days)
        return templates.TemplateResponse(request, "account_profile.html", _profile_context(
            request, stats, saved=False, error=str(exc), stats_days=days,
            entered_name=str(form.get("display_name", "")),
            entered_start=str(form.get("workday_start", request.state.user.workday_start)),
            entered_end=str(form.get("workday_end", request.state.user.workday_end)),
        ), status_code=422)
    return RedirectResponse("/my-schedule/profile?saved=1", status_code=303)
