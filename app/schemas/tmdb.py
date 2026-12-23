from typing import Literal

from pydantic import BaseModel, Field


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
