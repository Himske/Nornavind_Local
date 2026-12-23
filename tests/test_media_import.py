import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.main import app
from app.models.media import Media
from app.services import folders
from app.services.folders import FolderError
from tests.helpers import load_media_form, media_form_data


def test_import_form_is_prefilled_and_saves_editable_details(library_client):
    test_client, engine, _, responses = library_client

    page = load_media_form(test_client, responses)
    assert page.status_code == 200
    assert 'name="title" value="Original title"' in page.text
    assert ">Original overview</textarea>" in page.text
    assert 'name="genres" value="Drama"' in page.text
    assert 'name="folder"' in page.text
    assert 'name="csrf_token"' in page.text
    assert 'name="backdrop_path" value="/backdrop.jpg"' in page.text

    response = test_client.post("/tmdb/movie/11?q=a%20%26%20b&page=2", data=media_form_data(test_client))

    assert response.status_code == 200
    assert "Saved to library" in response.text
    assert 'href="/tmdb?q=a%20%26%20b&amp;page=2"' in response.text
    with Session(engine) as session:
        saved = session.scalar(select(Media))
        assert saved is not None
        assert (saved.media_type, saved.tmdb_id, saved.title) == ("movie", 11, "Edited title")
        assert (saved.overview, saved.genres, saved.runtime) == ("Edited overview", "Drama, Mystery", 121)
        assert saved.release_date.isoformat() == "2024-01-02"
        assert (saved.poster_path, saved.backdrop_path, saved.folder) == (
            "/movie.jpg",
            "/backdrop.jpg",
            r"\\NAS\Videos\Movies\Example",
        )
        saved_id = saved.id

    assert f'href="/movies/{saved_id}"' in test_client.get("/movies").text
    details = test_client.get(f"/movies/{saved_id}")
    assert details.status_code == 200
    assert "Edited title" in details.text
    assert "Edited overview" in details.text
    assert "Example Actor" in details.text
    assert "Example Role" in details.text


def test_import_tv_saves_season_count_and_network_share(library_client, monkeypatch):
    test_client, engine, _, responses = library_client
    load_media_form(test_client, responses, "tv")
    monkeypatch.setattr(folders, "choose_native_folder", lambda: r"\\NAS\Videos")
    data = media_form_data(test_client)
    data.pop("backdrop_path")
    data.update({"number_of_seasons": "2"})

    response = test_client.post("/tmdb/tv/11", data=data)

    assert response.status_code == 200
    with Session(engine) as session:
        saved = session.scalar(select(Media))
        assert saved is not None
        assert (saved.media_type, saved.number_of_seasons, saved.runtime, saved.folder) == (
            "tv",
            2,
            None,
            r"\\NAS\Videos",
        )
        assert saved.backdrop_path == ""


def test_import_rejects_an_overlong_backdrop_path(library_client):
    test_client, engine, _, responses = library_client
    load_media_form(test_client, responses)
    data = media_form_data(test_client)
    data["backdrop_path"] = "x" * 256

    response = test_client.post("/tmdb/movie/11", data=data)

    assert response.status_code == 422
    assert "backdrop_path" in response.text
    with Session(engine) as session:
        assert session.scalar(select(Media)) is None


def test_import_rejects_duplicates_without_overwriting(library_client):
    test_client, engine, _, responses = library_client
    load_media_form(test_client, responses)
    data = media_form_data(test_client)
    assert test_client.post("/tmdb/movie/11", data=data).status_code == 200
    data["title"] = "Should not replace"

    response = test_client.post("/tmdb/movie/11", data=data)

    assert response.status_code == 409
    assert "already been saved" in response.text
    assert 'value="Should not replace"' in response.text
    with Session(engine) as session:
        records = session.scalars(select(Media)).all()
        assert len(records) == 1
        assert records[0].title == "Edited title"


@pytest.mark.parametrize("folder", ["../outside", r"\\untrusted\share"])
def test_save_rejects_unissued_paths(library_client, folder):
    test_client, engine, _, responses = library_client
    load_media_form(test_client, responses)
    data = media_form_data(test_client)
    data["folder"] = folder

    response = test_client.post("/tmdb/movie/11", data=data)

    assert response.status_code == 410
    assert "Browse for the folder again" in response.text
    with Session(engine) as session:
        assert session.scalar(select(Media)) is None


def test_import_validation_and_csrf_fail_without_saving(library_client):
    test_client, engine, _, responses = library_client
    load_media_form(test_client, responses)
    data = media_form_data(test_client)
    data["release_date"] = "invalid"
    invalid = test_client.post("/tmdb/movie/11", data=data)
    assert invalid.status_code == 422
    assert "release_date" in invalid.text
    assert 'value="Edited title"' in invalid.text
    data["csrf_token"] = "wrong"
    assert test_client.post("/tmdb/movie/11", data=data).status_code == 403
    with Session(engine) as session:
        assert session.scalar(select(Media)) is None


def test_import_reports_unavailable_database(library_client, tmp_path, monkeypatch):
    test_client, _, _, responses = library_client
    load_media_form(test_client, responses)
    engine = create_engine(f"sqlite:///{(tmp_path / 'unmigrated.db').as_posix()}")

    def session_override():
        with Session(engine) as session:
            yield session

    monkeypatch.setitem(app.dependency_overrides, get_db, session_override)
    response = test_client.post("/tmdb/movie/11", data=media_form_data(test_client))

    assert response.status_code == 503
    assert "Run migrations" in response.text
    assert 'value="Edited title"' in response.text
    engine.dispose()


def test_import_reports_folder_that_became_unavailable(library_client, monkeypatch):
    test_client, engine, _, responses = library_client
    load_media_form(test_client, responses)
    data = media_form_data(test_client)

    def unavailable(_path):
        raise FolderError("The selected folder is unavailable.", 400)

    monkeypatch.setattr(folders, "resolve_folder", unavailable)

    response = test_client.post("/tmdb/movie/11", data=data)

    assert response.status_code == 400
    assert "folder is unavailable" in response.text
    with Session(engine) as session:
        assert session.scalar(select(Media)) is None
