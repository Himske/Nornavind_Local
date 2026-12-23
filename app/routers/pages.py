import logging
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import ValidationError
from sqlalchemy import Select, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.config import get_tmdb_token
from app.core.security import is_local_request, media_csrf_token, set_media_csrf_cookie, valid_media_csrf
from app.core.templates import templates
from app.database.session import get_db
from app.models.media import Media
from app.services.actors import sync_media_actors
from app.services.playback import PlaybackError, movie_file, movie_files, open_in_default_player
from app.services.tmdb import get_library_metadata, get_tmdb_client

router = APIRouter()
fallback_router = APIRouter()
logger = logging.getLogger(__name__)


def load_media(db: Session, statement: Select[tuple[Media]]) -> list[Media]:
    try:
        return list(db.scalars(statement))
    except SQLAlchemyError as exc:
        logger.exception("Could not load media from the database")
        raise HTTPException(
            status_code=503, detail="Database unavailable. Run migrations and check the server logs."
        ) from exc


def media_detail(
    request: Request,
    db: Session,
    media_id: int,
    media_type: Literal["movie", "tv"],
    error: str | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    media = load_media(db, select(Media).where(Media.id == media_id, Media.media_type == media_type))
    active = "movies" if media_type == "movie" else "tv"
    if not media:
        return templates.TemplateResponse(
            request, "404.html", {"active": active, "title": "Page not found"}, status_code=404
        )
    token = media_csrf_token(request)
    response = templates.TemplateResponse(
        request,
        "movie_detail.html" if media_type == "movie" else "tv_detail.html",
        {
            "active": active,
            "movie" if media_type == "movie" else "show": media[0],
            "csrf_token": token,
            "metadata_error": error,
        },
        status_code=status_code,
    )
    set_media_csrf_cookie(request, response, token)
    return response


@router.get("/", response_class=HTMLResponse)
def home(request: Request, db: Annotated[Session, Depends(get_db)]) -> HTMLResponse:
    recent = load_media(
        db, select(Media).where(Media.media_type.in_(("movie", "tv"))).order_by(Media.id.desc()).limit(5)
    )
    return templates.TemplateResponse(
        request,
        "home.html",
        {"active": "home", "recent": recent},
    )


@router.get("/movies", response_class=HTMLResponse)
def movies(request: Request, db: Annotated[Session, Depends(get_db)]) -> HTMLResponse:
    movies = load_media(db, select(Media).where(Media.media_type == "movie").order_by(Media.id.desc()))
    return templates.TemplateResponse(request, "movies.html", {"active": "movies", "movies": movies})


@router.get("/movies/{media_id:int}", response_class=HTMLResponse)
def movie_detail(request: Request, media_id: int, db: Annotated[Session, Depends(get_db)]) -> HTMLResponse:
    return media_detail(request, db, media_id, "movie")


@router.post("/movies/{media_id:int}/play", response_class=HTMLResponse)
def movie_player(
    request: Request,
    media_id: int,
    db: Annotated[Session, Depends(get_db)],
    csrf_token: Annotated[str | None, Form()] = None,
    file: Annotated[str | None, Form(max_length=255)] = None,
) -> HTMLResponse:
    if not is_local_request(request):
        raise HTTPException(status_code=403, detail="Playback is only available from this computer.")
    if not valid_media_csrf(request, csrf_token):
        raise HTTPException(status_code=403, detail="Invalid or expired form. Reload the page and try again.")
    records = load_media(db, select(Media).where(Media.id == media_id, Media.media_type == "movie"))
    if not records:
        raise HTTPException(status_code=404, detail="Movie not found.")
    movie = records[0]
    files: list[str] = []
    opened = False
    error = None
    status_code = 200
    try:
        files = movie_files(movie.folder)
        if not files:
            raise PlaybackError("No video files were found in this movie's folder.", 404)
        selected = file if file is not None else (files[0] if len(files) == 1 else None)
        if selected is not None:
            path = movie_file(movie.folder, selected)
            open_in_default_player(path)
            opened = True
    except PlaybackError as exc:
        error = exc.message
        status_code = exc.status_code
    return templates.TemplateResponse(
        request,
        "movie_player.html",
        {
            "active": "movies",
            "movie": movie,
            "files": files,
            "opened": opened,
            "error": error,
            "csrf_token": csrf_token,
        },
        status_code=status_code,
    )


@router.get("/tv", response_class=HTMLResponse)
def tv_shows(request: Request, db: Annotated[Session, Depends(get_db)]) -> HTMLResponse:
    shows = load_media(db, select(Media).where(Media.media_type == "tv").order_by(Media.id.desc()))
    return templates.TemplateResponse(request, "tv.html", {"active": "tv", "shows": shows})


@router.get("/tv/{media_id:int}", response_class=HTMLResponse)
def tv_detail(request: Request, media_id: int, db: Annotated[Session, Depends(get_db)]) -> HTMLResponse:
    return media_detail(request, db, media_id, "tv")


@router.post("/media/{media_id:int}/refresh", response_model=None)
async def refresh_media_metadata(
    request: Request,
    media_id: int,
    db: Annotated[Session, Depends(get_db)],
    client: Annotated[httpx.AsyncClient, Depends(get_tmdb_client)],
    token: Annotated[str | None, Depends(get_tmdb_token)],
) -> HTMLResponse | RedirectResponse:
    posted = await request.form()
    if not valid_media_csrf(request, posted.get("csrf_token")):
        raise HTTPException(status_code=403, detail="Invalid or expired form. Reload the page and try again.")
    records = await run_in_threadpool(load_media, db, select(Media).where(Media.id == media_id))
    if not records or records[0].media_type not in ("movie", "tv"):
        return templates.TemplateResponse(
            request, "404.html", {"active": "", "title": "Page not found"}, status_code=404
        )
    media = records[0]
    media_type: Literal["movie", "tv"] = "movie" if media.media_type == "movie" else "tv"
    if not token or not token.strip():
        return await run_in_threadpool(
            media_detail, request, db, media_id, media_type, "TMDB is not configured. Set TMDB_READ_ACCESS_TOKEN.", 503
        )
    try:
        metadata = await get_library_metadata(client, token.strip(), media_type, media.tmdb_id)
    except (httpx.HTTPError, ValidationError, ValueError):
        logger.exception("Could not retrieve cast and season information from TMDB")
        return await run_in_threadpool(
            media_detail, request, db, media_id, media_type, "TMDB cast or season information is unavailable.", 502
        )

    def save_metadata() -> None:
        media.cast_members = metadata.cast_members
        media.seasons = metadata.seasons
        sync_media_actors(db, media, metadata.cast_members)
        db.commit()

    try:
        await run_in_threadpool(save_metadata)
    except SQLAlchemyError:
        await run_in_threadpool(db.rollback)
        logger.exception("Could not refresh media metadata")
        return await run_in_threadpool(
            media_detail, request, db, media_id, media_type, "Database unavailable. Check the server logs.", 503
        )
    return RedirectResponse(f"/{'movies' if media_type == 'movie' else 'tv'}/{media_id}", status_code=303)


@fallback_router.get("/{section}", response_class=HTMLResponse)
async def skeleton_section(request: Request, section: str) -> HTMLResponse:
    labels = {
        "music": "Music",
        "collections": "Collections",
        "settings": "Settings",
    }
    if section not in labels:
        return templates.TemplateResponse(
            request,
            "404.html",
            {"active": "", "title": "Page not found"},
            status_code=404,
        )
    return templates.TemplateResponse(
        request,
        "section.html",
        {"active": section, "title": labels[section]},
    )
