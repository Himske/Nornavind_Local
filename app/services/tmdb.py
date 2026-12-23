import re
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Literal

import httpx

from app.schemas.tmdb import (
    CastData,
    Credits,
    EpisodeData,
    MediaDetails,
    PersonDetails,
    SearchResponse,
    SeasonData,
    SeasonDetails,
    SeriesSeasons,
)


@dataclass(frozen=True)
class LibraryMetadata:
    cast_members: list[CastData]
    seasons: list[SeasonData] | None


def image_url(path: str | None, size: Literal["w185", "w780"] = "w185") -> str | None:
    if path and re.fullmatch(r"/[A-Za-z0-9_-]+\.(?:jpg|jpeg|png|webp)", path, re.IGNORECASE):
        return f"https://image.tmdb.org/t/p/{size}{path}"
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


async def get_person_details(client: httpx.AsyncClient, token: str, person_id: int) -> PersonDetails:
    response = await client.get(f"person/{person_id}", headers={"Authorization": f"Bearer {token}"})
    response.raise_for_status()
    person = PersonDetails.model_validate(response.json())
    if person.id != person_id:
        raise ValueError("TMDB returned an unexpected person.")
    return person


async def get_library_metadata(
    client: httpx.AsyncClient, token: str, media_type: Literal["movie", "tv"], item_id: int
) -> LibraryMetadata:
    headers = {"Authorization": f"Bearer {token}"}
    credits_path = f"{media_type}/{item_id}/{'aggregate_credits' if media_type == 'tv' else 'credits'}"
    response = await client.get(credits_path, headers=headers)
    response.raise_for_status()
    credits = Credits.model_validate(response.json())
    cast_members: list[CastData] = []
    for credit in credits.cast:
        cast_member: CastData = {
            "name": credit.name,
            "character": credit.character
            or ", ".join(role.character for role in credit.roles if role.character)
            or None,
            "profile_path": credit.profile_path,
        }
        if credit.id is not None:
            cast_member["person_id"] = credit.id
        cast_members.append(cast_member)

    if media_type == "movie":
        return LibraryMetadata(cast_members=cast_members, seasons=None)

    response = await client.get(f"tv/{item_id}", headers=headers)
    response.raise_for_status()
    references = SeriesSeasons.model_validate(response.json())
    seasons: list[SeasonData] = []
    seen: set[int] = set()
    for reference in references.seasons:
        number = reference.season_number
        if number in seen:
            raise ValueError("TMDB returned a duplicate season number.")
        seen.add(number)
        response = await client.get(f"tv/{item_id}/season/{number}", headers=headers)
        response.raise_for_status()
        season = SeasonDetails.model_validate(response.json())
        if season.season_number != number:
            raise ValueError("TMDB returned an unexpected season.")
        episodes: list[EpisodeData] = [
            {
                "episode_number": episode.episode_number,
                "name": episode.name,
                "overview": episode.overview,
                "air_date": episode.air_date,
                "runtime": episode.runtime,
                "still_path": episode.still_path,
            }
            for episode in season.episodes
        ]
        seasons.append(
            {
                "season_number": number,
                "name": season.name,
                "overview": season.overview,
                "air_date": season.air_date,
                "poster_path": season.poster_path,
                "episodes": episodes,
            }
        )
    seasons.sort(key=lambda season: season["season_number"])
    for season in seasons:
        season["episodes"].sort(key=lambda episode: episode["episode_number"])
    return LibraryMetadata(cast_members=cast_members, seasons=seasons)
