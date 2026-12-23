import os
import re
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Literal

import httpx
from dotenv import load_dotenv
from pydantic import BaseModel, Field

load_dotenv(Path(__file__).resolve().parent / ".env")


class SearchResult(BaseModel):
    id: int = Field(gt=0)
    media_type: Literal["movie", "tv", "person"]
    title: str | None = None
    name: str | None = None
    release_date: str | None = None
    first_air_date: str | None = None
    overview: str | None = None
    known_for_department: str | None = None
    poster_path: str | None = None
    profile_path: str | None = None


class SearchResponse(BaseModel):
    results: list[SearchResult]
    total_pages: int = Field(ge=0)


class Genre(BaseModel):
    name: str


class MediaDetails(BaseModel):
    id: int = Field(gt=0)
    title: str | None = None
    name: str | None = None
    overview: str | None = None
    poster_path: str | None = None
    backdrop_path: str | None = None
    release_date: str | None = None
    first_air_date: str | None = None
    genres: list[Genre] = Field(default_factory=list)
    runtime: int | None = None
    number_of_seasons: int | None = None


def image_url(path: str | None) -> str | None:
    if path and re.fullmatch(r"/[A-Za-z0-9_-]+\.(?:jpg|jpeg|png|webp)", path, re.IGNORECASE):
        return f"https://image.tmdb.org/t/p/w185{path}"
    return None


def get_tmdb_token() -> str | None:
    return os.getenv("TMDB_READ_ACCESS_TOKEN")


async def get_tmdb_client() -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(base_url="https://api.themoviedb.org/3/", timeout=10.0) as client:
        yield client


async def search_tmdb(client: httpx.AsyncClient, token: str, query: str, page: int) -> SearchResponse:
    response = await client.get(
        "search/multi",
        params={"query": query, "page": page, "include_adult": "false"},
        headers={"Authorization": f"Bearer {token}"},
    )
    response.raise_for_status()
    return SearchResponse.model_validate(response.json())


async def get_media_details(
    client: httpx.AsyncClient, token: str, media_type: Literal["movie", "tv"], item_id: int
) -> MediaDetails:
    response = await client.get(f"{media_type}/{item_id}", headers={"Authorization": f"Bearer {token}"})
    response.raise_for_status()
    return MediaDetails.model_validate(response.json())
