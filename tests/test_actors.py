import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import get_tmdb_token
from app.database.session import get_db
from app.main import app
from app.models.actor import Actor, MediaActor
from tests.helpers import add_media


def test_actor_detail_fetches_and_stores_tmdb_data(library_client, tmdb_mock, monkeypatch):
    client, engine, _, _ = library_client
    requests, responses = tmdb_mock
    responses.append(
        httpx.Response(
            200,
            json={
                "id": 123,
                "name": "Actor <Name>",
                "biography": "First line.\nSecond <line>.",
                "birthday": "1980-02-03",
                "deathday": None,
                "place_of_birth": "A city",
                "known_for_department": "Acting",
                "profile_path": "/actor.jpg",
            },
        )
    )

    response = client.get("/actors/123", params={"back": "/movies/42"})

    assert response.status_code == 200
    assert requests[0].url.path == "/3/person/123"
    assert requests[0].headers["Authorization"] == "Bearer test-token"
    assert "Actor &lt;Name&gt;" in response.text
    assert "First line.\nSecond &lt;line&gt;." in response.text
    assert "1980-02-03" in response.text
    assert "A city" in response.text and "Acting" in response.text
    assert 'src="https://image.tmdb.org/t/p/w185/actor.jpg"' in response.text
    assert 'href="/movies/42"' in response.text
    assert "test-token" not in response.text
    assert "This product uses the TMDB API" in response.text
    with Session(engine) as session:
        actor = session.get(Actor, 123)
        assert actor is not None
        assert actor.details_loaded
        assert (actor.name, actor.biography, actor.birthday, actor.place_of_birth) == (
            "Actor <Name>",
            "First line.\nSecond <line>.",
            "1980-02-03",
            "A city",
        )

    monkeypatch.setitem(app.dependency_overrides, get_tmdb_token, lambda: None)
    cached = client.get("/actors/123")
    assert cached.status_code == 200
    assert "First line." in cached.text
    assert len(requests) == 1


def test_actor_detail_handles_missing_fields_and_untrusted_back_link(library_client, tmdb_mock):
    client, _, _, _ = library_client
    _, responses = tmdb_mock
    responses.append(httpx.Response(200, json={"id": 123, "name": "Actor", "profile_path": "//evil.test/photo.jpg"}))

    response = client.get("/actors/123", params={"back": "//evil.test"})

    assert response.status_code == 200
    assert "No biography available." in response.text
    assert 'href="/"' in response.text
    assert "evil.test" not in response.text


@pytest.mark.parametrize(
    ("api_response", "status", "message"),
    [
        (httpx.Response(404), 404, "This actor was not found on TMDB."),
        (httpx.Response(401), 502, "Actor details are unavailable."),
        (httpx.Response(200, content=b"not json"), 502, "Actor details are unavailable or invalid."),
        (httpx.Response(200, json={"id": 124, "name": "Different person"}), 502, "Actor details are unavailable"),
        (httpx.Response(200, json={"id": 123}), 502, "Actor details are unavailable or invalid."),
    ],
)
def test_actor_detail_reports_upstream_errors(library_client, tmdb_mock, api_response, status, message):
    client, engine, _, _ = library_client
    _, responses = tmdb_mock
    responses.append(api_response)

    response = client.get("/actors/123")

    assert response.status_code == status
    assert message in response.text
    with Session(engine) as session:
        assert session.get(Actor, 123) is None


def test_actor_detail_requires_configured_tmdb_token(library_client, tmdb_mock, monkeypatch):
    client, _, _, _ = library_client
    requests, _ = tmdb_mock
    monkeypatch.setitem(app.dependency_overrides, get_tmdb_token, lambda: None)

    response = client.get("/actors/123")

    assert response.status_code == 503
    assert "TMDB_READ_ACCESS_TOKEN" in response.text
    assert not requests


@pytest.mark.parametrize("path", ["/actors/0", "/actors/2147483648", "/actors/not-an-id"])
def test_actor_detail_rejects_invalid_ids_without_calling_tmdb(library_client, tmdb_mock, path):
    client, _, _, _ = library_client
    requests, _ = tmdb_mock
    response = client.get(path)

    assert response.status_code in (404, 422)
    assert not requests


def test_actor_page_lists_only_linked_movies_and_shows(library_client):
    client, engine, _, responses = library_client
    movie_id = add_media(engine, "movie", 1, "The Movie")
    show_id = add_media(engine, "tv", 2, "The Show")
    add_media(engine, "movie", 3, "Unrelated Film")
    with Session(engine) as session:
        session.add(Actor(id=123, name="Actor", details_loaded=True, biography="Stored biography"))
        session.flush()
        session.add_all([MediaActor(media_id=movie_id, actor_id=123), MediaActor(media_id=show_id, actor_id=123)])
        session.commit()

    response = client.get("/actors/123")

    assert response.status_code == 200
    assert "Stored biography" in response.text
    assert "The Movie" in response.text and f'href="/movies/{movie_id}"' in response.text
    assert "The Show" in response.text and f'href="/tv/{show_id}"' in response.text
    assert "Unrelated Film" not in response.text
    assert not responses


def test_actor_detail_reports_database_errors(library_client, tmp_path, monkeypatch):
    client, _, _, _ = library_client
    engine = create_engine(f"sqlite:///{(tmp_path / 'unmigrated.db').as_posix()}")

    def session_override():
        with Session(engine) as session:
            yield session

    monkeypatch.setitem(app.dependency_overrides, get_db, session_override)
    response = client.get("/actors/123")

    assert response.status_code == 503
    assert "Database unavailable" in response.text
    engine.dispose()


def test_older_cast_entries_remain_visible_and_prompt_for_refresh(library_client, tmdb_mock):
    client, engine, _, _ = library_client
    requests, _ = tmdb_mock
    movie_id = add_media(
        engine,
        "movie",
        1,
        "Movie",
        cast_members=[{"name": "Existing Actor", "character": "Role", "profile_path": None}],
    )

    response = client.get(f"/movies/{movie_id}")

    assert response.status_code == 200
    assert "Existing Actor" in response.text
    assert "Refresh from TMDB to enable actor details" in response.text
    assert 'href="/actors/' not in response.text
    assert not requests
