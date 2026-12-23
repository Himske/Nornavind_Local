import hmac
import logging
import re
import secrets
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlencode

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi import Path as PathParam
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from database import get_db
from folders import FolderError, FolderPicker, get_folder_picker
from media_form import MediaForm
from models import Media
from tmdb import get_media_details, get_tmdb_client, get_tmdb_token, image_url, search_tmdb

BASE_DIR = Path(__file__).resolve().parent
logger = logging.getLogger(__name__)

app = FastAPI(title="Nornavind Local")
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

templates = Jinja2Templates(directory=BASE_DIR / "templates")
templates.env.globals["tmdb_image_url"] = image_url


MOVIES = [
    {"title": "The Glass Shore", "year": "2024", "kind": "poster"},
    {"title": "Lost Horizons", "year": "2022", "kind": "screen"},
    {"title": "The Quiet Room", "year": "2021", "kind": "disc"},
    {"title": "Silver Dunes", "year": "2023", "kind": "poster"},
    {"title": "Final Approach", "year": "2018", "kind": "screen"},
    {"title": "Echoes", "year": "2022", "kind": "music"},
    {"title": "Black Ridge", "year": "2021", "kind": "poster"},
    {"title": "The Last Signal", "year": "2020", "kind": "screen"},
    {"title": "Velvet Skies", "year": "2019", "kind": "disc"},
    {"title": "Along the River", "year": "2022", "kind": "poster"},
    {"title": "The Northern Line", "year": "2023", "kind": "screen"},
    {"title": "Paper Towns", "year": "2019", "kind": "poster"},
    {"title": "Red Horizon", "year": "2021", "kind": "disc"},
    {"title": "Winter Light", "year": "2022", "kind": "music"},
    {"title": "A Better Tomorrow", "year": "2023", "kind": "poster"},
]

TV_SHOWS = [
    {"title": "Northbound", "meta": "2023  ·  2 Seasons  ·  Drama, Thriller", "kind": "screen"},
    {"title": "The Long Night", "meta": "2022  ·  1 Season  ·  Mystery", "kind": "poster"},
    {"title": "New Orders", "meta": "2021  ·  2 Seasons  ·  Drama", "kind": "screen"},
]


@app.get("/", response_class=HTMLResponse)
async def home(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "home.html",
        {"active": "home", "continue_watching": MOVIES[:3], "recent": MOVIES[:5]},
    )


@app.get("/movies", response_class=HTMLResponse)
async def movies(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "movies.html", {"active": "movies", "movies": MOVIES})


@app.get("/movies/{title}", response_class=HTMLResponse)
async def movie_detail(request: Request, title: str) -> HTMLResponse:
    movie = next((item for item in MOVIES if item["title"].lower().replace(" ", "-") == title), MOVIES[0])
    return templates.TemplateResponse(
        request,
        "movie_detail.html",
        {"active": "movies", "movie": movie},
    )


@app.get("/tv", response_class=HTMLResponse)
async def tv_shows(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "tv.html", {"active": "tv", "shows": TV_SHOWS})


@app.get("/tv/{title}", response_class=HTMLResponse)
async def tv_detail(request: Request, title: str) -> HTMLResponse:
    show = next((item for item in TV_SHOWS if item["title"].lower().replace(" ", "-") == title), TV_SHOWS[0])
    return templates.TemplateResponse(
        request,
        "tv_detail.html",
        {"active": "tv", "show": show},
    )


@app.get("/tmdb", response_class=HTMLResponse)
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


@app.get("/tmdb/{media_type}/{item_id}", response_class=HTMLResponse)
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
    csrf_token = request.cookies.get("media_form_csrf", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", csrf_token):
        csrf_token = secrets.token_urlsafe(32)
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
    response.set_cookie(
        "media_form_csrf", csrf_token, httponly=True, samesite="strict", secure=request.url.scheme == "https"
    )
    return response


def valid_media_csrf(request: Request, token: object) -> bool:
    cookie = request.cookies.get("media_form_csrf")
    return isinstance(token, str) and bool(cookie) and hmac.compare_digest(token.encode(), cookie.encode())


@app.post("/media-folders")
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


@app.post("/tmdb/{media_type}/{item_id}", response_class=HTMLResponse, response_model=None)
async def save_tmdb_details(
    request: Request,
    media_type: Literal["movie", "tv"],
    item_id: Annotated[int, PathParam(gt=0, le=2147483647)],
    db: Annotated[Session, Depends(get_db)],
    picker: Annotated[FolderPicker, Depends(get_folder_picker)],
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
    )
    try:
        db.add(media)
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


@app.get("/tmdb/saved", response_class=HTMLResponse)
async def media_saved(
    request: Request,
    q: Annotated[str, Query(max_length=200)] = "",
    page: Annotated[int, Query(ge=1, le=500)] = 1,
) -> HTMLResponse:
    return templates.TemplateResponse(request, "tmdb_saved.html", {"active": "tmdb", "query": q, "page": page})


@app.get("/{section}", response_class=HTMLResponse)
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
