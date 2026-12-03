"""Public client download pages."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.controller.page_controller import templates


router = APIRouter(prefix="/download", tags=["downloads"])


@router.get("", include_in_schema=False)
def client_download_page() -> RedirectResponse:
    return RedirectResponse("/download/windows", status_code=302)


@router.get("/android", response_class=HTMLResponse)
def android_download_page(request: Request) -> HTMLResponse:
    release = request.app.state.android_release_feed.current()
    return templates.TemplateResponse(
        request, "android_download.html",
        {"release": release, "size_mib": f"{release.size / (1024 * 1024):.1f}" if release else ""},
        headers={"Cache-Control": "no-cache"},
    )
