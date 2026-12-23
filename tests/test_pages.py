from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.main import app
from tests.helpers import add_media


def test_empty_library_pages_show_clear_messages(library_client):
    client, _, _, _ = library_client

    home = client.get("/")
    movies = client.get("/movies")
    shows = client.get("/tv")

    assert home.status_code == movies.status_code == shows.status_code == 200
    assert "Watch history is not available yet." in home.text
    assert "No media added yet." in home.text
    assert "No movies added yet." in movies.text
    assert "No TV shows added yet." in shows.text
    assert "The Glass Shore" not in home.text
    assert "Northbound" not in shows.text


def test_library_lists_filter_types_and_link_duplicate_titles_by_id(library_client):
    client, engine, _, _ = library_client
    first = add_media(engine, "movie", 11, "Shared <Title>", poster_path="/poster.jpg", release_date=date(2024, 1, 2))
    second = add_media(engine, "movie", 12, "Shared <Title>", poster_path="//untrusted.test/image.jpg")
    show = add_media(engine, "tv", 11, "Only a show")

    movies = client.get("/movies")
    shows = client.get("/tv")

    assert movies.status_code == shows.status_code == 200
    assert movies.text.count("Shared &lt;Title&gt;") == 2
    assert f'href="/movies/{first}"' in movies.text
    assert f'href="/movies/{second}"' in movies.text
    assert 'src="https://image.tmdb.org/t/p/w185/poster.jpg"' in movies.text
    assert "untrusted.test" not in movies.text
    assert "2024" in movies.text
    assert "Only a show" not in movies.text
    assert f'href="/tv/{show}"' in shows.text
    assert "Only a show" in shows.text
    assert "Shared &lt;Title&gt;" not in shows.text


def test_home_shows_five_most_recent_movies_and_shows(library_client):
    client, engine, _, _ = library_client
    ids = [
        add_media(engine, "movie" if number % 2 == 0 else "tv", number + 1, f"Entry {number}") for number in range(6)
    ]

    response = client.get("/")

    assert response.status_code == 200
    assert "Entry 0" not in response.text
    for number in range(1, 6):
        prefix = "movies" if number % 2 == 0 else "tv"
        assert f'href="/{prefix}/{ids[number]}"' in response.text
    assert response.text.index("Entry 5") < response.text.index("Entry 1")
    assert "52%" not in response.text


def test_movie_detail_displays_saved_metadata_and_artwork(library_client):
    client, engine, _, _ = library_client
    movie_id = add_media(
        engine,
        "movie",
        1,
        "Actual <Movie>",
        overview="Actual overview",
        release_date=date(2021, 5, 6),
        runtime=121,
        genres="Drama, Mystery",
        poster_path="/poster.jpg",
        backdrop_path="/backdrop.jpg",
        folder=r"\\NAS\Videos\Actual",
    )

    response = client.get(f"/movies/{movie_id}")

    assert response.status_code == 200
    for value in (
        "Actual &lt;Movie&gt;",
        "Actual overview",
        "2021",
        "121 min",
        "Drama, Mystery",
        r"\\NAS\Videos\Actual",
    ):
        assert value in response.text
    assert "https://image.tmdb.org/t/p/w185/poster.jpg" in response.text
    assert "https://image.tmdb.org/t/p/w780/backdrop.jpg" in response.text
    assert "Ellis Ward" not in response.text
    assert "1080p" not in response.text


def test_tv_detail_displays_saved_metadata_without_fabricated_episodes(library_client):
    client, engine, _, _ = library_client
    show_id = add_media(
        engine, "tv", 2, "Actual show", overview="A real synopsis", number_of_seasons=1, genres="Comedy"
    )

    response = client.get(f"/tv/{show_id}")

    assert response.status_code == 200
    assert "Actual show" in response.text
    assert "A real synopsis" in response.text
    assert "1 season" in response.text
    assert "Comedy" in response.text
    assert "Season information has not been loaded." in response.text
    assert "The Long Night" not in response.text


def test_detail_pages_reject_missing_and_wrong_type_ids(library_client):
    client, engine, _, _ = library_client
    movie_id = add_media(engine, "movie", 1, "Movie")
    show_id = add_media(engine, "tv", 2, "Show")

    for path in (f"/movies/{show_id}", f"/tv/{movie_id}", "/movies/9999", "/tv/9999", "/movies/not-an-id"):
        assert client.get(path).status_code == 404


@pytest.mark.parametrize("path", ["/", "/movies", "/tv", "/movies/1", "/tv/1"])
def test_library_pages_report_database_errors(library_client, tmp_path, monkeypatch, path):
    client, _, _, _ = library_client
    engine = create_engine(f"sqlite:///{(tmp_path / 'unmigrated.db').as_posix()}")

    def session_override():
        with Session(engine) as session:
            yield session

    monkeypatch.setitem(app.dependency_overrides, get_db, session_override)
    response = client.get(path)

    assert response.status_code == 503
    assert "Run migrations" in response.text
    engine.dispose()


def test_static_assets_are_available(client):
    response = client.get("/static/folders.js")
    assert response.status_code == 200
    assert "browse-folders" in response.text


def test_skeleton_section_pages_are_available(client):
    response = client.get("/music")
    assert response.status_code == 200
    assert "Music page skeleton" in response.text


def test_unknown_page_returns_not_found(client):
    response = client.get("/unknown")
    assert response.status_code == 404
    assert "Page not found" in response.text
