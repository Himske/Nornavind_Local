from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(title="Nornavind Local")
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

templates = Jinja2Templates(directory=BASE_DIR / "templates")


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
