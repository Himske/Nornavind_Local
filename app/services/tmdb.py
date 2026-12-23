import re
from collections.abc import AsyncIterator
from typing import Literal

import httpx

from app.schemas.tmdb import MediaDetails, SearchResponse


def image_url(path: str | None) -> str | None:
    if path and re.fullmatch(r"/[A-Za-z0-9_-]+\.(?:jpg|jpeg|png|webp)", path, re.IGNORECASE):
        return f"https://image.tmdb.org/t/p/w185{path}"
    return None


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
