"""Public Windows installer and update endpoints.

Three distribution tiers share one manifest:
1. `url` - Cloudflare R2 (or another HTTPS CDN), the primary download;
2. the local file in `windows_release_dir`, served by this app;
3. `mirror_url` - the GitHub release asset, linked from the page for manual use.
"""

from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

from app.controller.page_controller import templates
from app.service.windows_release_service import WindowsRelease, current_windows_release, update_file


router = APIRouter(prefix="/download/windows", tags=["downloads"])
_REVALIDATE = {"Cache-Control": "no-cache"}


def _current_release(request: Request) -> tuple[WindowsRelease, Path | None] | None:
    settings = request.app.state.settings
    return current_windows_release(
        Path(settings.windows_release_dir), allow_bundled_preview=settings.app_mode == "local",
    )


@router.get("", response_class=HTMLResponse)
def windows_download_page(request: Request) -> HTMLResponse:
    published = _current_release(request)
    release, path = published if published else (None, None)
    size_bytes = release.size if release and release.size is not None else (
        path.stat().st_size if path is not None else None)
    return templates.TemplateResponse(request, "windows_download.html", {
        "release": release,
        "size_mib": f"{size_bytes / (1024 * 1024):.1f}" if size_bytes else "",
        "local_available": path is not None,
    }, headers=_REVALIDATE)


@router.api_route("/installer", methods=["GET", "HEAD"])
def download_windows_installer(request: Request):
    """Primary installer: redirect to the CDN when configured, else stream locally."""
    published = _current_release(request)
    if not published:
        raise HTTPException(404, "当前没有可下载的 Windows 安装包。")
    release, path = published
    if release.url:
        return RedirectResponse(release.url, status_code=302, headers=_REVALIDATE)
    if path is None:
        raise HTTPException(404, "当前没有可下载的 Windows 安装包。")
    return FileResponse(path, filename=release.filename, headers=_REVALIDATE)


@router.api_route("/local", methods=["GET", "HEAD"])
def download_windows_installer_local(request: Request):
    """Explicit local copy, offered beside the CDN download when both exist."""
    published = _current_release(request)
    if not published:
        raise HTTPException(404, "当前没有可下载的 Windows 安装包。")
    release, path = published
    if path is None:
        raise HTTPException(404, "本站没有可直连的安装包，请使用下载页提供的地址。")
    return FileResponse(path, filename=release.filename, headers=_REVALIDATE)


@router.api_route("/updates/{filename}", methods=["GET", "HEAD"])
def windows_update_file(request: Request, filename: str) -> FileResponse:
    path = update_file(Path(request.app.state.settings.windows_release_dir), filename)
    if path is None:
        raise HTTPException(404, "Windows 更新文件不存在。")
    return FileResponse(path, headers=_REVALIDATE)
