from datetime import date
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator


class MediaForm(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: Annotated[str, Field(min_length=1, max_length=255)]
    overview: Annotated[str, Field(max_length=10000)] = ""
    release_date: date | None = None
    genres: Annotated[str, Field(max_length=500)] = ""
    runtime: Annotated[int | None, Field(ge=0, le=100000)] = None
    number_of_seasons: Annotated[int | None, Field(ge=0, le=10000)] = None
    poster_path: Annotated[str, Field(max_length=255)] = ""
    backdrop_path: Annotated[str, Field(max_length=255)] = ""
    folder: Annotated[str, Field(min_length=1, max_length=4096)]

    @field_validator("release_date", "runtime", "number_of_seasons", mode="before")
    @classmethod
    def empty_as_none(cls, value: object) -> object:
        return None if value == "" else value
