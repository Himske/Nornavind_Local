import httpx
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_tmdb_token
from app.main import app
from app.models.actor import Actor, MediaActor
from app.models.media import Media
from app.routers import pages
from tests.helpers import add_media, load_media_form, media_form_data


def test_tv_import_stores_cast_seasons_and_episodes_for_offline_details(library_client, tmdb_mock):
    client, engine, _, responses = library_client
    requests, _ = tmdb_mock
    load_media_form(client, responses, "tv")
    responses[:] = [
        httpx.Response(
            200,
            json={
                "cast": [
                    {
                        "id": 123,
                        "name": "Actor <One>",
                        "roles": [{"character": "Hero"}, {"character": "Narrator"}],
                        "profile_path": "/actor.jpg",
                    }
                ]
            },
        ),
        httpx.Response(200, json={"seasons": [{"season_number": 1}, {"season_number": 0}]}),
        httpx.Response(
            200,
            json={
                "season_number": 1,
                "name": "First season",
                "overview": "Season description",
                "air_date": "2023-01-01",
                "episodes": [
                    {"episode_number": 2, "name": "Second episode", "runtime": 45},
                    {
                        "episode_number": 1,
                        "name": "First episode",
                        "overview": "Episode description",
                        "still_path": "/still.jpg",
                        "air_date": "2023-01-02",
                    },
                ],
            },
        ),
        httpx.Response(200, json={"season_number": 0, "name": "Specials", "episodes": []}),
    ]

    response = client.post("/tmdb/tv/11", data=media_form_data(client))

    assert response.status_code == 200
    assert [request.url.path for request in requests[1:]] == [
        "/3/tv/11/aggregate_credits",
        "/3/tv/11",
        "/3/tv/11/season/1",
        "/3/tv/11/season/0",
    ]
    with Session(engine) as session:
        saved = session.scalar(select(Media))
        assert saved is not None
        assert saved.cast_members == [
            {"person_id": 123, "name": "Actor <One>", "character": "Hero, Narrator", "profile_path": "/actor.jpg"}
        ]
        assert saved.seasons is not None
        assert [season["season_number"] for season in saved.seasons] == [0, 1]
        assert [episode["episode_number"] for episode in saved.seasons[1]["episodes"]] == [1, 2]
        saved_id = saved.id
        assert session.get(MediaActor, (saved_id, 123)) is not None
        actor = session.get(Actor, 123)
        assert actor is not None and actor.name == "Actor <One>"
        assert not actor.details_loaded

    request_count = len(requests)
    detail = client.get(f"/tv/{saved_id}")
    assert detail.status_code == 200
    for text in ("Actor &lt;One&gt;", "Hero, Narrator", "Specials", "First season", "First episode", "45 min"):
        assert text in detail.text
    assert "https://image.tmdb.org/t/p/w185/actor.jpg" in detail.text
    assert "https://image.tmdb.org/t/p/w185/still.jpg" in detail.text
    assert f'href="/actors/123?back=/tv/{saved_id}"' in detail.text
    assert len(requests) == request_count


def test_existing_movie_can_refresh_cast_without_changing_user_metadata(library_client, tmdb_mock):
    client, engine, _, responses = library_client
    requests, _ = tmdb_mock
    movie_id = add_media(engine, "movie", 77, "User edited title", overview="User edited overview")
    page = client.get(f"/movies/{movie_id}")
    assert "Cast information has not been loaded." in page.text
    token = client.cookies["media_form_csrf"]
    assert client.post(f"/media/{movie_id}/refresh", data={"csrf_token": "wrong"}).status_code == 403
    assert not requests

    responses.append(httpx.Response(200, json={"cast": [{"id": 456, "name": "New Actor", "character": "New Role"}]}))
    response = client.post(f"/media/{movie_id}/refresh", data={"csrf_token": token})

    assert response.status_code == 200
    assert "New Actor" in response.text and "New Role" in response.text
    assert requests[0].url.path == "/3/movie/77/credits"
    assert requests[0].headers["Authorization"] == "Bearer test-token"
    with Session(engine) as session:
        media = session.get(Media, movie_id)
        assert media is not None
        assert (media.title, media.overview) == ("User edited title", "User edited overview")
        assert media.cast_members == [
            {"person_id": 456, "name": "New Actor", "character": "New Role", "profile_path": None}
        ]
        assert media.seasons is None
    assert f'href="/actors/456?back=/movies/{movie_id}"' in response.text


def test_refresh_replaces_links_without_losing_shared_actor_details(library_client):
    client, engine, _, responses = library_client
    first_id = add_media(engine, "movie", 1, "First")
    second_id = add_media(engine, "movie", 2, "Second")
    with Session(engine) as session:
        session.add(Actor(id=100, name="Cached", biography="Cached biography", details_loaded=True))
        session.flush()
        session.add_all([MediaActor(media_id=first_id, actor_id=100), MediaActor(media_id=second_id, actor_id=100)])
        session.commit()

    client.get(f"/movies/{first_id}")
    responses.append(httpx.Response(200, json={"cast": [{"id": 101, "name": "New"}, {"id": 101, "name": "New"}]}))
    response = client.post(f"/media/{first_id}/refresh", data={"csrf_token": client.cookies["media_form_csrf"]})

    assert response.status_code == 200
    client.get(f"/movies/{second_id}")
    responses.append(httpx.Response(200, json={"cast": [{"id": 100, "name": "New credit name"}]}))
    response = client.post(f"/media/{second_id}/refresh", data={"csrf_token": client.cookies["media_form_csrf"]})
    assert response.status_code == 200
    with Session(engine) as session:
        assert session.get(MediaActor, (first_id, 100)) is None
        assert session.get(MediaActor, (second_id, 100)) is not None
        assert session.get(MediaActor, (first_id, 101)) is not None
        cached_actor = session.get(Actor, 100)
        assert cached_actor is not None
        assert (cached_actor.name, cached_actor.biography) == ("Cached", "Cached biography")
        assert len(session.scalars(select(MediaActor).where(MediaActor.media_id == first_id)).all()) == 1


def test_refreshed_movie_and_show_appear_on_shared_actor_page(library_client):
    client, engine, _, responses = library_client
    movie_id = add_media(engine, "movie", 10, "A Movie")
    show_id = add_media(engine, "tv", 20, "A Show")
    client.get(f"/movies/{movie_id}")
    responses.append(httpx.Response(200, json={"cast": [{"id": 123, "name": "Shared Actor"}]}))
    assert (
        client.post(f"/media/{movie_id}/refresh", data={"csrf_token": client.cookies["media_form_csrf"]}).status_code
        == 200
    )
    client.get(f"/tv/{show_id}")
    responses.extend(
        [
            httpx.Response(200, json={"cast": [{"id": 123, "name": "Shared Actor"}]}),
            httpx.Response(200, json={"seasons": []}),
            httpx.Response(200, json={"id": 123, "name": "Shared Actor", "biography": "Actor biography"}),
        ]
    )
    assert (
        client.post(f"/media/{show_id}/refresh", data={"csrf_token": client.cookies["media_form_csrf"]}).status_code
        == 200
    )

    response = client.get("/actors/123")

    assert response.status_code == 200
    assert "Actor biography" in response.text
    assert f'href="/movies/{movie_id}"' in response.text
    assert f'href="/tv/{show_id}"' in response.text


def test_refresh_database_failure_rolls_back_cast_and_links(library_client, monkeypatch):
    client, engine, _, responses = library_client
    old_cast = [{"person_id": 100, "name": "Old Actor", "character": None, "profile_path": None}]
    movie_id = add_media(engine, "movie", 1, "Movie", cast_members=old_cast)
    with Session(engine) as session:
        session.add(Actor(id=100, name="Old Actor"))
        session.flush()
        session.add(MediaActor(media_id=movie_id, actor_id=100))
        session.commit()
    client.get(f"/movies/{movie_id}")
    responses.append(httpx.Response(200, json={"cast": [{"id": 101, "name": "New Actor"}]}))
    sync = pages.sync_media_actors

    def fail_after_sync(db, media, cast):
        sync(db, media, cast)
        raise SQLAlchemyError("Simulated database error")

    monkeypatch.setattr(pages, "sync_media_actors", fail_after_sync)
    response = client.post(f"/media/{movie_id}/refresh", data={"csrf_token": client.cookies["media_form_csrf"]})

    assert response.status_code == 503
    assert "Database unavailable" in response.text
    with Session(engine) as session:
        media = session.get(Media, movie_id)
        assert media is not None
        assert media.cast_members == old_cast
        assert session.get(MediaActor, (movie_id, 100)) is not None
        assert session.get(MediaActor, (movie_id, 101)) is None
        assert session.get(Actor, 101) is None


def test_failed_tv_refresh_preserves_previously_saved_metadata(library_client, tmdb_mock):
    client, engine, _, responses = library_client
    requests, _ = tmdb_mock
    old_cast = [{"name": "Saved Actor", "character": None, "profile_path": None}]
    old_seasons = [{"season_number": 1, "name": "Saved season", "episodes": []}]
    show_id = add_media(engine, "tv", 77, "Show", cast_members=old_cast, seasons=old_seasons)
    client.get(f"/tv/{show_id}")
    responses.extend(
        [
            httpx.Response(200, json={"cast": [{"name": "Replacement"}]}),
            httpx.Response(200, json={"seasons": [{"season_number": 1}]}),
            httpx.Response(503),
        ]
    )

    response = client.post(f"/media/{show_id}/refresh", data={"csrf_token": client.cookies["media_form_csrf"]})

    assert response.status_code == 502
    assert "TMDB cast or season information is unavailable." in response.text
    assert "Saved Actor" in response.text and "Saved season" in response.text
    assert "Replacement" not in response.text
    assert len(requests) == 3
    with Session(engine) as session:
        media = session.get(Media, show_id)
        assert media is not None
        assert media.cast_members == old_cast
        assert media.seasons == old_seasons


def test_failed_import_does_not_save_media_or_discard_edits(library_client):
    client, engine, _, responses = library_client
    load_media_form(client, responses)
    responses[:] = [httpx.Response(503)]

    response = client.post("/tmdb/movie/11", data=media_form_data(client))

    assert response.status_code == 502
    assert "TMDB cast or season information is unavailable." in response.text
    assert 'value="Edited title"' in response.text
    with Session(engine) as session:
        assert session.scalar(select(Media)) is None


def test_refresh_reports_missing_token_without_calling_tmdb(library_client, tmdb_mock, monkeypatch):
    client, engine, _, _ = library_client
    requests, _ = tmdb_mock
    movie_id = add_media(engine, "movie", 3, "Movie")
    client.get(f"/movies/{movie_id}")
    monkeypatch.setitem(app.dependency_overrides, get_tmdb_token, lambda: None)

    response = client.post(f"/media/{movie_id}/refresh", data={"csrf_token": client.cookies["media_form_csrf"]})

    assert response.status_code == 503
    assert "TMDB_READ_ACCESS_TOKEN" in response.text
    assert not requests
