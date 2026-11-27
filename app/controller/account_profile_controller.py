"""Personal account display settings."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool

from app.controller.page_controller import templates


router = APIRouter(prefix="/my-schedule/profile", tags=["account-profile"])


@router.get("", response_class=HTMLResponse)
def profile_page(request: Request, saved: bool = False, section: str = "basic"):
    """Render settings and honor links created for the former model page."""
    if section == "models":
        return RedirectResponse("/my-schedule/profile#resume-models", status_code=302)
    return templates.TemplateResponse(request, "account_profile.html", {
        "user": request.state.user, "saved": saved, "error": "",
    })


@router.post("", response_class=HTMLResponse)
async def update_profile(request: Request):
    form = await request.form()
    try:
        await run_in_threadpool(request.app.state.auth_service.update_preferences,
            request.state.user.id, str(form.get("display_name", "")),
            str(form.get("workday_start", request.state.user.workday_start)),
            str(form.get("workday_end", request.state.user.workday_end)),
        )
    except ValueError as exc:
        return templates.TemplateResponse(request, "account_profile.html", {
            "user": request.state.user, "saved": False, "error": str(exc),
            "entered_name": str(form.get("display_name", "")),
            "entered_start": str(form.get("workday_start", request.state.user.workday_start)),
            "entered_end": str(form.get("workday_end", request.state.user.workday_end)),
        }, status_code=422)
    return RedirectResponse("/my-schedule/profile?saved=1", status_code=303)
