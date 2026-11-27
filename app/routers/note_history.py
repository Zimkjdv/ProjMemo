"""Native note history pages and confirmed mutations."""

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from ..presentation import page_context, templates
from ..services import note_history
from ..submissions import MutationRoute
from ..web_security import NO_STORE_HEADERS


router = APIRouter(route_class=MutationRoute)


def settings_page(request: Request, *, error="", status_code=200):
    return templates.TemplateResponse(
        request, "note_history_settings.html", page_context(request, policy=note_history.settings(), error=error),
        status_code=status_code, headers=NO_STORE_HEADERS,
    )


@router.get("/settings/note-history", response_class=HTMLResponse)
def show_settings(request: Request):
    return settings_page(request)


@router.post("/settings/note-history")
def save_settings(note_history_keep: int = Form(...), note_history_enabled: bool = Form(False),
                  acknowledged: bool = Form(False)):
    note_history.save_settings(note_history_enabled, note_history_keep, acknowledged)
    return RedirectResponse("/settings/note-history?notice=saved", 303, headers=NO_STORE_HEADERS)


def history_page(request: Request, note_id: int, *, version_id=None, page=1, error="", status_code=200):
    values = note_history.history(note_id, version_id=version_id, page=page)
    if request.method == "POST":
        return_to = f"/note-history/{note_id}" + (f"?version_id={version_id}" if version_id is not None else "")
        values.update(return_to=return_to, safe_return_to=return_to)
    return templates.TemplateResponse(
        request, "note_history.html", page_context(request, error=error, **values),
        status_code=status_code, headers=NO_STORE_HEADERS,
    )


@router.get("/note-history/{note_id}", response_class=HTMLResponse)
def show_history(request: Request, note_id: int, version_id: int | None = None, page: int = 1):
    return history_page(request, note_id, version_id=version_id, page=page)


@router.post("/note-history/{note_id}/versions/{version_id}/restore")
def restore_version(note_id: int, version_id: int, expected: str = Form(""), confirmed: bool = Form(False)):
    note_history.restore(note_id, version_id, expected, confirmed)
    return RedirectResponse(f"/note-history/{note_id}?notice=saved", 303, headers=NO_STORE_HEADERS)


@router.post("/note-history/{note_id}/cleanup")
def cleanup_versions(note_id: int, mode: str = Form(""), expected: str = Form(""), confirmed: bool = Form(False)):
    note_history.cleanup(note_id, mode, expected, confirmed)
    return RedirectResponse(f"/note-history/{note_id}?notice=saved", 303, headers=NO_STORE_HEADERS)
