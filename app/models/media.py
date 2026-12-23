from datetime import date

from sqlalchemy import JSON, Date, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.schemas.tmdb import CastData, SeasonData


class Base(DeclarativeBase):
    pass


class Media(Base):
    __tablename__ = "media"
    __table_args__ = (UniqueConstraint("media_type", "tmdb_id", name="uq_media_type_tmdb_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    media_type: Mapped[str] = mapped_column(String(5), nullable=False)
    tmdb_id: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    overview: Mapped[str] = mapped_column(Text, nullable=False)
    release_date: Mapped[date | None] = mapped_column(Date)
    genres: Mapped[str] = mapped_column(String(500), nullable=False)
    runtime: Mapped[int | None] = mapped_column(Integer)
    number_of_seasons: Mapped[int | None] = mapped_column(Integer)
    poster_path: Mapped[str] = mapped_column(String(255), nullable=False)
    backdrop_path: Mapped[str] = mapped_column(String(255), nullable=False, server_default="")
    folder: Mapped[str] = mapped_column(Text, nullable=False)
    cast_members: Mapped[list[CastData] | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    seasons: Mapped[list[SeasonData] | None] = mapped_column(JSON(none_as_null=True), nullable=True)
