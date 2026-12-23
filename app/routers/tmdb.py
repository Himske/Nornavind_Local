import logging
from typing import Annotated, Literal
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi import Path as PathParam
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.config import get_tmdb_token
from app.core.security import media_csrf_token, set_media_csrf_cookie, valid_media_csrf
from app.core.templates import templates
from app.database.session import get_db
from app.models.media import Media
from app.schemas.media import MediaForm
from app.services.actors import sync_media_actors
from app.services.folders import FolderError, FolderPicker, get_folder_picker
from app.services.tmdb import get_library_metadata, get_media_details, get_tmdb_client, search_tmdb

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/tmdb", response_class=HTMLResponse)
async def tmdb_search(
    request: Request,
    client: Annotated[httpx.AsyncClient, Depends(get_tmdb_client)],
    token: Annotated[str | None, Depends(get_tmdb_token)],
    q: Annotated[str, Query(max_length=200)] = "",
    page: Annotated[int, Query(ge=1, le=500)] = 1,
) -> HTMLResponse:
    query = q.strip()
    results = None
    error = None
    status_code = 200
    if query:
        if not token or not token.strip():
            error = "TMDB search is not configured. Set TMDB_READ_ACCESS_TOKEN on the server."
            status_code = 503
        else:
            try:
                results = await search_tmdb(client, token.strip(), query, page)
            except (httpx.HTTPError, ValidationError, ValueError):
                error = "TMDB search is unavailable or returned an invalid response. Please try again later."
                status_code = 502

    return templates.TemplateResponse(
        request,
        "tmdb.html",
        {"active": "tmdb", "query": query, "results": results, "page": page, "error": error},
        status_code=status_code,
    )


@router.get("/tmdb/{media_type}/{item_id}", response_class=HTMLResponse)
async def tmdb_details(
    request: Request,
    media_type: Literal["movie", "tv"],
    item_id: Annotated[int, PathParam(gt=0, le=2147483647)],
    client: Annotated[httpx.AsyncClient, Depends(get_tmdb_client)],
    token: Annotated[str | None, Depends(get_tmdb_token)],
    q: Annotated[str, Query(max_length=200)] = "",
    page: Annotated[int, Query(ge=1, le=500)] = 1,
) -> HTMLResponse:
    details = None
    error = None
    status_code = 200
    if not token or not token.strip():
        error = "TMDB is not configured. Set TMDB_READ_ACCESS_TOKEN on the server."
        status_code = 503
    else:
        try:
            details = await get_media_details(client, token.strip(), media_type, item_id)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                error = "This title was not found on TMDB."
                status_code = 404
            else:
                error = "TMDB details are unavailable. Please try again later."
                status_code = 502
        except (httpx.HTTPError, ValidationError, ValueError):
            error = "TMDB details are unavailable or invalid. Please try again later."
            status_code = 502

    form = {}
    if details:
        form = {
            "title": details.title or details.name or "",
            "overview": details.overview or "",
            "release_date": details.release_date or details.first_air_date or "",
            "genres": ", ".join(genre.name for genre in details.genres),
            "runtime": details.runtime if details.runtime is not None else "",
            "number_of_seasons": details.number_of_seasons if details.number_of_seasons is not None else "",
            "poster_path": details.poster_path or "",
            "backdrop_path": details.backdrop_path or "",
            "folder": "",
            "folder_display": "",
        }
    return render_tmdb_details(request, media_type, q, page, form, error, status_code)


def render_tmdb_details(
    request: Request,
    media_type: Literal["movie", "tv"],
    query: str,
    page: int,
    form: dict[str, object],
    error: str | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    csrf_token = media_csrf_token(request)
    response = templates.TemplateResponse(
        request,
        "tmdb_details.html",
        {
            "active": "tmdb",
            "form": form,
            "media_type": media_type,
            "query": query,
            "page": page,
            "error": error,
            "csrf_token": csrf_token,
            "item_id": request.path_params["item_id"],
        },
        status_code=status_code,
    )
    set_media_csrf_cookie(request, response, csrf_token)
    return response


@router.post("/tmdb/{media_type}/{item_id}", response_class=HTMLResponse, response_model=None)
async def save_tmdb_details(
    request: Request,
    media_type: Literal["movie", "tv"],
    item_id: Annotated[int, PathParam(gt=0, le=2147483647)],
    db: Annotated[Session, Depends(get_db)],
    picker: Annotated[FolderPicker, Depends(get_folder_picker)],
    client: Annotated[httpx.AsyncClient, Depends(get_tmdb_client)],
    token: Annotated[str | None, Depends(get_tmdb_token)],
    q: Annotated[str, Query(max_length=200)] = "",
    page: Annotated[int, Query(ge=1, le=500)] = 1,
) -> HTMLResponse | RedirectResponse:
    posted = await request.form()
    if not valid_media_csrf(request, posted.get("csrf_token")):
        raise HTTPException(status_code=403, detail="Invalid or expired form. Reload the page and try again.")

    fields = (
        "title",
        "overview",
        "release_date",
        "genres",
        "runtime",
        "number_of_seasons",
        "poster_path",
        "backdrop_path",
        "folder",
        "folder_display",
    )
    form: dict[str, object] = {field: posted.get(field, "") for field in fields}
    try:
        data = MediaForm.model_validate(form)
        folder = await run_in_threadpool(picker.selected_folder, data.folder)
    except ValidationError as exc:
        message = "; ".join(f"{'.'.join(map(str, issue['loc']))}: {issue['msg']}" for issue in exc.errors())
        return render_tmdb_details(request, media_type, q, page, form, message, 422)
    except FolderError as exc:
        return render_tmdb_details(request, media_type, q, page, form, exc.message, exc.status_code)

    try:
        existing = db.scalar(select(Media.id).where(Media.media_type == media_type, Media.tmdb_id == item_id))
    except SQLAlchemyError:
        logger.exception("Could not check for existing media")
        return render_tmdb_details(
            request, media_type, q, page, form, "Database unavailable. Run migrations and check the server logs.", 503
        )
    if existing is not None:
        return render_tmdb_details(request, media_type, q, page, form, "This title has already been saved.", 409)
    if not token or not token.strip():
        return render_tmdb_details(
            request,
            media_type,
            q,
            page,
            form,
            "TMDB is not configured. Set TMDB_READ_ACCESS_TOKEN on the server.",
            503,
        )
    try:
        metadata = await get_library_metadata(client, token.strip(), media_type, item_id)
    except (httpx.HTTPError, ValidationError, ValueError):
        logger.exception("Could not retrieve cast and season information from TMDB")
        return render_tmdb_details(
            request, media_type, q, page, form, "TMDB cast or season information is unavailable. Try again later.", 502
        )

    media = Media(
        media_type=media_type,
        tmdb_id=item_id,
        title=data.title,
        overview=data.overview,
        release_date=data.release_date,
        genres=data.genres,
        runtime=data.runtime if media_type == "movie" else None,
        number_of_seasons=data.number_of_seasons if media_type == "tv" else None,
        poster_path=data.poster_path,
        backdrop_path=data.backdrop_path,
        folder=folder,
        cast_members=metadata.cast_members,
        seasons=metadata.seasons,
    )
    try:
        db.add(media)
        sync_media_actors(db, media, metadata.cast_members)
        db.commit()
    except IntegrityError:
        db.rollback()
        try:
            existing = db.scalar(select(Media.id).where(Media.media_type == media_type, Media.tmdb_id == item_id))
        except SQLAlchemyError:
            logger.exception("Could not check for existing media")
            return render_tmdb_details(
                request, media_type, q, page, form, "Database unavailable. Check the server logs.", 503
            )
        if existing is not None:
            return render_tmdb_details(request, media_type, q, page, form, "This title has already been saved.", 409)
        logger.exception("Could not save media due to a database integrity error")
        return render_tmdb_details(
            request, media_type, q, page, form, "Unable to save media. Check the server logs.", 503
        )
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Could not save media")
        return render_tmdb_details(
            request, media_type, q, page, form, "Database unavailable. Run migrations and check the server logs.", 503
        )
    return RedirectResponse(f"/tmdb/saved?{urlencode({'q': q, 'page': page})}", status_code=303)


@router.get("/tmdb/saved", response_class=HTMLResponse)
async def media_saved(
    request: Request,
    q: Annotated[str, Query(max_length=200)] = "",
    page: Annotated[int, Query(ge=1, le=500)] = 1,
) -> HTMLResponse:
    return templates.TemplateResponse(request, "tmdb_saved.html", {"active": "tmdb", "query": q, "page": page})
