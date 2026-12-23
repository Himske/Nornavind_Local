from typing import Literal, NotRequired, TypedDict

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


class PersonDetails(BaseModel):
    id: int = Field(gt=0)
    name: str = Field(min_length=1)
    biography: str | None = None
    birthday: str | None = None
    deathday: str | None = None
    place_of_birth: str | None = None
    known_for_department: str | None = None
    profile_path: str | None = None


class CreditRole(BaseModel):
    character: str | None = None


class Credit(BaseModel):
    id: int | None = Field(default=None, gt=0)
    name: str
    character: str | None = None
    profile_path: str | None = None
    roles: list[CreditRole] = Field(default_factory=list)


class Credits(BaseModel):
    cast: list[Credit]


class SeasonReference(BaseModel):
    season_number: int = Field(ge=0)


class SeriesSeasons(BaseModel):
    seasons: list[SeasonReference]


class EpisodeDetails(BaseModel):
    episode_number: int = Field(ge=0)
    name: str | None = None
    overview: str | None = None
    air_date: str | None = None
    runtime: int | None = Field(default=None, ge=0)
    still_path: str | None = None


class SeasonDetails(BaseModel):
    season_number: int = Field(ge=0)
    name: str | None = None
    overview: str | None = None
    air_date: str | None = None
    poster_path: str | None = None
    episodes: list[EpisodeDetails]


class CastData(TypedDict):
    name: str
    character: str | None
    profile_path: str | None
    person_id: NotRequired[int]


class EpisodeData(TypedDict):
    episode_number: int
    name: str | None
    overview: str | None
    air_date: str | None
    runtime: int | None
    still_path: str | None


class SeasonData(TypedDict):
    season_number: int
    name: str | None
    overview: str | None
    air_date: str | None
    poster_path: str | None
    episodes: list[EpisodeData]
