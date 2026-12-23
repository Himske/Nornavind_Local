from alembic.config import Config
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import Session

from alembic import command
from app.core.config import PROJECT_ROOT
from app.database.session import database_url
from app.models.actor import Actor, MediaActor
from app.models.media import Media


def test_default_database_stays_at_project_root(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)

    assert database_url() == f"sqlite:///{(PROJECT_ROOT / 'nornavind.db').as_posix()}"


def test_backdrop_migration_preserves_existing_media(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'old.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config("alembic.ini")
    command.upgrade(config, "20261223_01")
    engine = create_engine(url)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO media (media_type, tmdb_id, title, overview, genres, poster_path, folder) "
                "VALUES ('movie', 1, 'Existing', '', '', '/poster.jpg', 'Movies')"
            )
        )

    command.upgrade(config, "head")

    with Session(engine) as session:
        saved = session.scalar(select(Media))
        assert saved is not None
        assert (saved.title, saved.poster_path, saved.backdrop_path, saved.folder) == (
            "Existing",
            "/poster.jpg",
            "",
            "Movies",
        )

    command.downgrade(config, "20261223_01")
    assert "backdrop_path" not in {column["name"] for column in inspect(engine).get_columns("media")}
    with engine.connect() as connection:
        assert connection.execute(text("SELECT title, folder FROM media")).one() == ("Existing", "Movies")
    engine.dispose()


def test_actor_migration_backfills_valid_cast_and_preserves_legacy_entries(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'old-actors.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config("alembic.ini")
    command.upgrade(config, "20261223_03")
    engine = create_engine(url)
    cast = [
        {"person_id": 123, "name": "Actor", "profile_path": "/actor.jpg", "character": "Role"},
        {"person_id": 123, "name": "Actor", "profile_path": None},
        {"name": "Legacy", "profile_path": None},
        {"person_id": -1, "name": "Invalid"},
    ]
    with Session(engine) as session:
        for tmdb_id, media_type in ((1, "movie"), (2, "tv")):
            session.add(
                Media(
                    media_type=media_type,
                    tmdb_id=tmdb_id,
                    title=f"Media {tmdb_id}",
                    overview="",
                    genres="",
                    poster_path="",
                    backdrop_path="",
                    folder="folder",
                    cast_members=cast,
                )
            )
        session.commit()

    command.upgrade(config, "head")

    with Session(engine) as session:
        actors = session.scalars(select(Actor)).all()
        assert len(actors) == 1
        assert (actors[0].id, actors[0].name, actors[0].profile_path, actors[0].details_loaded) == (
            123,
            "Actor",
            "/actor.jpg",
            False,
        )
        assert len(session.scalars(select(MediaActor)).all()) == 2
        assert all(media.cast_members == cast for media in session.scalars(select(Media)))
    command.downgrade(config, "20261223_03")
    assert "actors" not in inspect(engine).get_table_names()
    assert "media_actors" not in inspect(engine).get_table_names()
    with Session(engine) as session:
        assert all(media.cast_members == cast for media in session.scalars(select(Media)))
    engine.dispose()


def test_metadata_migration_preserves_existing_media_and_can_be_reversed(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'old.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config("alembic.ini")
    command.upgrade(config, "20261223_02")
    engine = create_engine(url)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO media (media_type, tmdb_id, title, overview, genres, poster_path, folder) "
                "VALUES ('movie', 1, 'Existing', '', '', '', 'Movies')"
            )
        )

    command.upgrade(config, "head")

    with Session(engine) as session:
        saved = session.scalar(select(Media))
        assert saved is not None
        assert (saved.title, saved.cast_members, saved.seasons) == ("Existing", None, None)

    command.downgrade(config, "20261223_02")
    columns = {column["name"] for column in inspect(engine).get_columns("media")}
    assert "cast_members" not in columns and "seasons" not in columns
    with engine.connect() as connection:
        assert connection.execute(text("SELECT title, folder FROM media")).one() == ("Existing", "Movies")
    engine.dispose()
