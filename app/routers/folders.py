from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app.core.security import valid_media_csrf
from app.services.folders import FolderError, FolderPicker, get_folder_picker

router = APIRouter()


@router.post("/media-folders")
def choose_media_folder(
    request: Request,
    response: Response,
    picker: Annotated[FolderPicker, Depends(get_folder_picker)],
) -> dict[str, str] | None:
    if (
        request.client is None
        or request.client.host not in {"127.0.0.1", "::1"}
        or request.url.hostname not in {"127.0.0.1", "::1", "localhost"}
    ):
        raise HTTPException(status_code=403, detail="The folder picker is only available from this computer.")
    if not valid_media_csrf(request, request.headers.get("X-CSRF-Token")):
        raise HTTPException(status_code=403, detail="Invalid or expired form. Reload the page and try again.")
    response.headers["Cache-Control"] = "no-store"
    try:
        return picker.choose()
    except FolderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
