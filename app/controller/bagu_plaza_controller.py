"""Server-rendered 八股 card plaza with private bookmark/notes."""

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from app.controller.page_controller import templates
from app.core.dependencies import get_bagu_plaza_service
from app.service.bagu_plaza_service import BaguPlazaService

router = APIRouter(prefix="/my-schedule/bagu", tags=["bagu-plaza"])


@router.get("/plaza", response_class=HTMLResponse)
def bagu_plaza(request: Request, q: str = "", technology: str = "", topic: str = "",
               status: str = "", depth: str = "", marked: int = 0,
               page: int = 1, batch: bool = False,
               service: BaguPlazaService = Depends(get_bagu_plaza_service)):
    status = status if status in {"VERIFIED", "DRAFT", "RAW", "CONFLICTED", "REJECTED"} else ""
    try:
        depth_value = int(depth) if str(depth).strip() else None
    except (TypeError, ValueError):
        depth_value = None
    depth_value = depth_value if depth_value in {1, 2, 3, 4, 5} else None
    items, total, marked_count = service.list_cards(
        q=q[:120], technology=technology[:80], topic=topic[:80], status=status,
        depth=depth_value, marked_only=marked == 1, page=max(1, page), page_size=24,
    )
    next_page = max(1, page) + 1 if max(1, page) * 24 < total else None
    if batch:
        return JSONResponse({
            "html": templates.get_template("_bagu_plaza_cards.html").render(
                items=items, csrf_token=getattr(request.state, "csrf_token", "")),
            "next_page": next_page, "total": total,
        })
    return templates.TemplateResponse(request, "bagu_plaza.html", {
        "items": items, "total": total, "q": q, "technology": technology,
        "topic": topic, "status": status, "depth": depth_value, "marked": marked,
        "page": max(1, page), "next_page": next_page,
        "filters": service.filters(), "marked_count": marked_count,
    })


@router.get("/plaza/{card_id}", response_class=HTMLResponse)
def bagu_plaza_detail(card_id: str, request: Request,
                      service: BaguPlazaService = Depends(get_bagu_plaza_service)):
    result = service.get(card_id)
    if not result:
        raise HTTPException(status_code=404, detail="八股卡片不存在")
    card, annotation = result
    return templates.TemplateResponse(request, "bagu_plaza_detail.html", {
        "card": card, "annotation": annotation,
        "csrf_token": getattr(request.state, "csrf_token", ""),
    })


@router.post("/{card_id}/annotation")
async def annotate_bagu(card_id: str, request: Request,
                        service: BaguPlazaService = Depends(get_bagu_plaza_service)):
    form = await request.form()
    marked = str(form.get("marked", "")).casefold() in {"1", "true", "on", "yes"}
    try:
        if "note" in form:
            service.annotate(card_id, marked=marked, note=str(form["note"]))
        elif service.sync_favorites({card_id: marked})["missing"]:
            raise LookupError("八股卡片不存在")
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    target = str(form.get("next", "")).strip()
    if not target.startswith("/my-schedule/bagu/plaza"):
        target = f"/my-schedule/bagu/plaza/{card_id}"
    return RedirectResponse(target, status_code=303)
