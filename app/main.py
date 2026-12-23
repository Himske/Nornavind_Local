from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.core.config import APP_DIR
from app.routers import actors, folders, pages, tmdb

app = FastAPI(title="Nornavind Local")
app.mount("/static", StaticFiles(directory=APP_DIR / "static"), name="static")
app.include_router(pages.router)
app.include_router(actors.router)
app.include_router(tmdb.router)
app.include_router(folders.router)
app.include_router(pages.fallback_router)
