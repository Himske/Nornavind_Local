from alembic.config import Config
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import Session

from alembic import command
from app.core.config import PROJECT_ROOT
from app.database.session import database_url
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
