import os

import httpx
import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import Session

import folders
from alembic import command
from database import get_db
from folders import FolderError, FolderPicker, get_folder_picker, resolve_folder
from main import app
from models import Media
from tmdb import get_tmdb_client, get_tmdb_token

client = TestClient(app)


def test_home_page_displays_library_sections():
    response = client.get("/")

    assert response.status_code == 200
    assert "Good evening" in response.text
    assert "Continue Watching" in response.text
    assert "Recently Added" in response.text


def test_movies_page_lists_library_grid():
    response = client.get("/movies")

    assert response.status_code == 200
    assert "<h1>Movies</h1>" in response.text
    assert "The Glass Shore" in response.text


def test_movie_detail_page_is_available():
    response = client.get("/movies/the-glass-shore")

    assert response.status_code == 200
    assert "Available Files" in response.text


def test_tv_detail_page_lists_episodes():
    response = client.get("/tv/northbound")

    assert response.status_code == 200
    assert "Seasons" in response.text
    assert "The Long Night" in response.text


def test_skeleton_section_pages_are_available():
    response = client.get("/music")

    assert response.status_code == 200
    assert "Music page skeleton" in response.text


def test_unknown_page_returns_not_found():
    response = client.get("/unknown")

    assert response.status_code == 404
    assert "Page not found" in response.text


@pytest.fixture
def tmdb_mock(monkeypatch):
    requests = []
    responses = []

    def handle(request):
        requests.append(request)
        return responses.pop(0)

    async def client_override():
        async with httpx.AsyncClient(
            base_url="https://api.themoviedb.org/3/", transport=httpx.MockTransport(handle)
        ) as tmdb_client:
            yield tmdb_client

    monkeypatch.setitem(app.dependency_overrides, get_tmdb_client, client_override)
    monkeypatch.setitem(app.dependency_overrides, get_tmdb_token, lambda: "test-token")
    return requests, responses


def test_tmdb_search_lists_movies_tv_and_people(tmdb_mock):
    requests, responses = tmdb_mock
    responses.append(
        httpx.Response(
            200,
            json={
                "results": [
                    {"id": 11, "media_type": "movie", "title": "A <Film>", "release_date": "2024-01-01"},
                    {"id": 22, "media_type": "tv", "name": "A Show", "first_air_date": "2022-01-01"},
                    {"id": 33, "media_type": "person", "name": "A Person", "known_for_department": "Acting"},
                ],
                "total_pages": 3,
            },
        )
    )

    response = client.get("/tmdb", params={"q": " a & b ", "page": 2})

    assert response.status_code == 200
    assert requests[0].url.path == "/3/search/multi"
    assert dict(requests[0].url.params) == {"query": "a & b", "page": "2", "include_adult": "false"}
    assert requests[0].headers["Authorization"] == "Bearer test-token"
    assert "A &lt;Film&gt;" in response.text
    assert "A Show" in response.text and "A Person" in response.text
    assert "Movie" in response.text and "TV show" in response.text and "Person" in response.text
    assert "2024-01-01" in response.text and "2022-01-01" in response.text and "Acting" in response.text
    assert '<th scope="col">Release date</th>' in response.text
    assert 'href="https://www.themoviedb.org' not in response.text
    assert "This product uses the TMDB API" in response.text
    assert "q=a%20%26%20b&amp;page=3" in response.text
    assert "test-token" not in response.text


def test_tmdb_search_displays_artwork_and_details_buttons_only_for_titles(tmdb_mock):
    _, responses = tmdb_mock
    responses.append(
        httpx.Response(
            200,
            json={
                "results": [
                    {"id": 11, "media_type": "movie", "title": "Movie", "poster_path": "/movie.jpg"},
                    {"id": 22, "media_type": "tv", "name": "Show", "poster_path": None},
                    {"id": 33, "media_type": "person", "name": "Person", "profile_path": "/person.jpg"},
                    {"id": 44, "media_type": "person", "name": "No Photo", "profile_path": "//evil.test/image.jpg"},
                ],
                "total_pages": 2,
            },
        )
    )

    response = client.get("/tmdb", params={"q": "a & b", "page": 2})

    assert response.status_code == 200
    assert 'src="https://image.tmdb.org/t/p/w185/movie.jpg"' in response.text
    assert 'src="https://image.tmdb.org/t/p/w185/person.jpg"' in response.text
    assert response.text.count("No image available") == 2
    assert "<td>—</td>" in response.text
    assert "evil.test" not in response.text
    assert 'href="/tmdb/movie/11?q=a%20%26%20b&amp;page=2"' in response.text
    assert 'href="/tmdb/tv/22?q=a%20%26%20b&amp;page=2"' in response.text
    assert response.text.count('class="tmdb-details-button"') == 2
    assert "/tmdb/person/" not in response.text


@pytest.mark.parametrize(
    ("media_type", "payload", "title", "extra"),
    [
        (
            "movie",
            {
                "id": 11,
                "title": "Movie title",
                "poster_path": "/movie.jpg",
                "backdrop_path": "/backdrop.jpg",
                "release_date": "2024-01-01",
                "runtime": 120,
                "overview": "Movie overview",
                "genres": [{"name": "Drama"}],
            },
            "Movie title",
            'name="runtime" min="0" max="100000" value="120"',
        ),
        (
            "tv",
            {"id": 11, "name": "Show title", "first_air_date": "2020-01-01", "number_of_seasons": 2},
            "Show title",
            'name="number_of_seasons" min="0" max="10000" value="2"',
        ),
    ],
)
def test_tmdb_details_loads_matching_movie_or_show(tmdb_mock, media_type, payload, title, extra):
    requests, responses = tmdb_mock
    responses.append(httpx.Response(200, json=payload))

    response = client.get(f"/tmdb/{media_type}/11", params={"q": "a & b", "page": 2})

    assert response.status_code == 200
    assert requests[0].url.path == f"/3/{media_type}/11"
    assert requests[0].headers["Authorization"] == "Bearer test-token"
    assert title in response.text and extra in response.text
    assert f"https://www.themoviedb.org/{media_type}/11" in response.text
    assert 'href="/tmdb?q=a%20%26%20b&amp;page=2"' in response.text
    assert "This product uses the TMDB API" in response.text
    if media_type == "movie":
        assert 'src="https://image.tmdb.org/t/p/w185/movie.jpg"' in response.text
        assert "Movie overview" in response.text and "Drama" in response.text
    else:
        assert "No image available" in response.text
        assert '<textarea name="overview" rows="5" maxlength="10000"></textarea>' in response.text
    assert "test-token" not in response.text


@pytest.mark.parametrize(
    ("api_response", "expected_status", "message"),
    [
        (httpx.Response(404), 404, "This title was not found"),
        (httpx.Response(401), 502, "TMDB details are unavailable"),
        (httpx.Response(200, json={}), 502, "TMDB details are unavailable or invalid"),
    ],
)
def test_tmdb_details_reports_upstream_errors(tmdb_mock, api_response, expected_status, message):
    _, responses = tmdb_mock
    responses.append(api_response)

    response = client.get("/tmdb/movie/11")

    assert response.status_code == expected_status
    assert message in response.text


def test_tmdb_details_reports_missing_token(tmdb_mock, monkeypatch):
    requests, _ = tmdb_mock
    monkeypatch.setitem(app.dependency_overrides, get_tmdb_token, lambda: None)

    response = client.get("/tmdb/tv/11")

    assert response.status_code == 503
    assert "TMDB_READ_ACCESS_TOKEN" in response.text
    assert not requests


@pytest.mark.parametrize("path", ["/tmdb/person/11", "/tmdb/movie/0"])
def test_tmdb_details_rejects_unsupported_types_and_invalid_ids(tmdb_mock, path):
    requests, _ = tmdb_mock

    response = client.get(path)

    assert response.status_code == 422
    assert not requests


def test_tmdb_empty_query_does_not_call_api(tmdb_mock):
    requests, _ = tmdb_mock

    response = client.get("/tmdb", params={"q": "   "})

    assert response.status_code == 200
    assert "Enter a search term" in response.text
    assert not requests


def test_tmdb_no_results_are_distinct_from_an_error(tmdb_mock):
    _, responses = tmdb_mock
    responses.append(httpx.Response(200, json={"results": [], "total_pages": 0}))

    response = client.get("/tmdb", params={"q": "missing"})

    assert response.status_code == 200
    assert "No results found" in response.text


def test_tmdb_search_reports_missing_token(tmdb_mock, monkeypatch):
    requests, _ = tmdb_mock
    monkeypatch.setitem(app.dependency_overrides, get_tmdb_token, lambda: None)

    response = client.get("/tmdb", params={"q": "movie"})

    assert response.status_code == 503
    assert "TMDB_READ_ACCESS_TOKEN" in response.text
    assert not requests


@pytest.mark.parametrize(
    "api_response",
    [httpx.Response(401), httpx.Response(200, content=b"not json"), httpx.Response(200, json={})],
)
def test_tmdb_search_reports_api_and_response_errors(tmdb_mock, api_response):
    _, responses = tmdb_mock
    responses.append(api_response)

    response = client.get("/tmdb", params={"q": "movie"})

    assert response.status_code == 502
    assert "TMDB search is unavailable" in response.text
    assert "No results found" not in response.text


def test_tmdb_search_reports_timeouts(monkeypatch):
    def handle(request):
        raise httpx.ReadTimeout("Timed out", request=request)

    async def client_override():
        async with httpx.AsyncClient(
            base_url="https://api.themoviedb.org/3/", transport=httpx.MockTransport(handle)
        ) as tmdb_client:
            yield tmdb_client

    monkeypatch.setitem(app.dependency_overrides, get_tmdb_client, client_override)
    monkeypatch.setitem(app.dependency_overrides, get_tmdb_token, lambda: "test-token")

    response = client.get("/tmdb", params={"q": "movie"})

    assert response.status_code == 502
    assert "TMDB search is unavailable" in response.text


@pytest.mark.parametrize("page", [0, 501])
def test_tmdb_rejects_out_of_range_pages(tmdb_mock, page):
    requests, _ = tmdb_mock

    response = client.get("/tmdb", params={"q": "movie", "page": page})

    assert response.status_code == 422
    assert not requests


@pytest.fixture
def library_client(tmp_path, monkeypatch, tmdb_mock):
    monkeypatch.delenv("MEDIA_ROOT", raising=False)
    monkeypatch.setattr(folders, "choose_native_folder", lambda: r"\\NAS\Videos\Movies\Example")
    monkeypatch.setattr(folders, "resolve_folder", lambda path: path)
    picker = FolderPicker()
    monkeypatch.setitem(app.dependency_overrides, get_folder_picker, lambda: picker)
    url = f"sqlite:///{(tmp_path / 'test.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    command.upgrade(Config("alembic.ini"), "head")
    engine = create_engine(url)

    def session_override():
        with Session(engine) as session:
            yield session

    monkeypatch.setitem(app.dependency_overrides, get_db, session_override)
    with TestClient(app, base_url="http://localhost", client=("127.0.0.1", 50000)) as test_client:
        yield test_client, engine, picker, tmdb_mock[1]
    engine.dispose()


def load_media_form(test_client, responses, media_type="movie"):
    payload = {
        "id": 11,
        "title": "Original title",
        "overview": "Original overview",
        "release_date": "2024-01-02",
        "genres": [{"name": "Drama"}],
        "poster_path": "/movie.jpg",
        "backdrop_path": "/backdrop.jpg",
        "runtime": 120,
    }
    if media_type == "tv":
        payload = {"id": 11, "name": "Original show", "number_of_seasons": 2}
    responses.append(httpx.Response(200, json=payload))
    return test_client.get(f"/tmdb/{media_type}/11", params={"q": "a & b", "page": 2})


def choose_folder(test_client):
    return test_client.post(
        "/media-folders",
        headers={"X-CSRF-Token": test_client.cookies["media_form_csrf"]},
    )


def media_form_data(test_client):
    choice = choose_folder(test_client)
    assert choice.status_code == 200
    return {
        "csrf_token": test_client.cookies["media_form_csrf"],
        "title": "Edited title",
        "overview": "Edited overview",
        "release_date": "2024-01-02",
        "genres": "Drama, Mystery",
        "runtime": "121",
        "poster_path": "/movie.jpg",
        "backdrop_path": "/backdrop.jpg",
        "folder": choice.json()["token"],
        "folder_display": choice.json()["path"],
    }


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


@pytest.mark.parametrize("path", [r"\\NAS\Videos\Movies\Example", r"C:\Media\Movies"])
def test_native_picker_returns_selected_path_and_token(library_client, monkeypatch, path):
    test_client, _, _, responses = library_client
    load_media_form(test_client, responses)
    monkeypatch.setattr(folders, "choose_native_folder", lambda: path)
    response = choose_folder(test_client)

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["path"] == path
    assert response.json()["token"] != path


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


def test_native_picker_requires_csrf_and_local_host(library_client):
    test_client, _, _, responses = library_client
    load_media_form(test_client, responses)
    assert test_client.post("/media-folders").status_code == 403
    assert test_client.get("/media-folders").status_code == 404
    assert (
        test_client.post(
            "/media-folders",
            headers={"X-CSRF-Token": test_client.cookies["media_form_csrf"], "Host": "untrusted.example"},
        ).status_code
        == 403
    )
    with TestClient(app, base_url="http://localhost", client=("192.0.2.1", 50000)) as remote_client:
        remote_client.cookies.set("media_form_csrf", test_client.cookies["media_form_csrf"])
        response = remote_client.post(
            "/media-folders",
            headers={"X-CSRF-Token": test_client.cookies["media_form_csrf"]},
        )
    assert response.status_code == 403
    assert "only available from this computer" in response.text


def test_native_picker_reports_dialog_errors(library_client, monkeypatch):
    test_client, _, _, responses = library_client
    load_media_form(test_client, responses)

    def fail():
        raise FolderError("Unable to open the native folder picker.", 503)

    monkeypatch.setattr(folders, "choose_native_folder", fail)
    response = choose_folder(test_client)

    assert response.status_code == 503
    assert "Unable to open the native folder picker" in response.text


def test_native_picker_cancellation_preserves_existing_selection(library_client, monkeypatch):
    test_client, _, picker, responses = library_client
    load_media_form(test_client, responses)
    selection = choose_folder(test_client).json()
    monkeypatch.setattr(folders, "choose_native_folder", lambda: "")

    response = choose_folder(test_client)

    assert response.status_code == 200
    assert response.json() is None
    assert picker.selected_folder(selection["token"]) == selection["path"]


@pytest.mark.skipif(os.name != "nt", reason="The native picker requires Windows")
def test_native_picker_opens_dialog_and_releases_window(monkeypatch):
    tkinter = pytest.importorskip("tkinter")
    from tkinter import filedialog

    calls = []

    class Root:
        def withdraw(self):
            calls.append("withdraw")

        def attributes(self, key, value):
            calls.append((key, value))

        def destroy(self):
            calls.append("destroy")

    root = Root()
    monkeypatch.setattr(tkinter, "Tk", lambda: root)

    def select(**kwargs):
        assert kwargs == {"parent": root, "title": "Select media folder", "mustexist": True}
        return r"\\NAS\Videos"

    monkeypatch.setattr(filedialog, "askdirectory", select)
    assert folders.choose_native_folder() == r"\\NAS\Videos"
    assert calls == ["withdraw", ("-topmost", True), "destroy"]


def test_resolve_folder_rejects_missing_files_and_non_directories(tmp_path):
    file = tmp_path / "file"
    file.touch()
    with pytest.raises(FolderError, match="not a directory"):
        resolve_folder(str(file))
    with pytest.raises(FolderError, match="unavailable"):
        resolve_folder(str(tmp_path / "missing"))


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


def test_native_picker_rejects_expired_tokens(library_client, monkeypatch):
    test_client, _, _, responses = library_client
    load_media_form(test_client, responses)
    monkeypatch.setattr(folders, "LOCATION_LIFETIME", -1)
    token = choose_folder(test_client).json()["token"]

    data = media_form_data(test_client)
    data["folder"] = token
    response = test_client.post("/tmdb/movie/11", data=data)

    assert response.status_code == 410
    assert "expired" in response.text
