import httpx
import pytest

from app.core.config import get_tmdb_token
from app.main import app
from app.services.tmdb import get_tmdb_client


def test_tmdb_search_lists_movies_tv_and_people(client, tmdb_mock):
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


def test_tmdb_search_displays_artwork_and_details_buttons_only_for_titles(client, tmdb_mock):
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
def test_tmdb_details_loads_matching_movie_or_show(client, tmdb_mock, media_type, payload, title, extra):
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
def test_tmdb_details_reports_upstream_errors(client, tmdb_mock, api_response, expected_status, message):
    _, responses = tmdb_mock
    responses.append(api_response)

    response = client.get("/tmdb/movie/11")

    assert response.status_code == expected_status
    assert message in response.text


def test_tmdb_details_reports_missing_token(client, tmdb_mock, monkeypatch):
    requests, _ = tmdb_mock
    monkeypatch.setitem(app.dependency_overrides, get_tmdb_token, lambda: None)

    response = client.get("/tmdb/tv/11")

    assert response.status_code == 503
    assert "TMDB_READ_ACCESS_TOKEN" in response.text
    assert not requests


@pytest.mark.parametrize("path", ["/tmdb/person/11", "/tmdb/movie/0"])
def test_tmdb_details_rejects_unsupported_types_and_invalid_ids(client, tmdb_mock, path):
    requests, _ = tmdb_mock

    response = client.get(path)

    assert response.status_code == 422
    assert not requests


def test_tmdb_empty_query_does_not_call_api(client, tmdb_mock):
    requests, _ = tmdb_mock

    response = client.get("/tmdb", params={"q": "   "})

    assert response.status_code == 200
    assert "Enter a search term" in response.text
    assert not requests


def test_tmdb_no_results_are_distinct_from_an_error(client, tmdb_mock):
    _, responses = tmdb_mock
    responses.append(httpx.Response(200, json={"results": [], "total_pages": 0}))

    response = client.get("/tmdb", params={"q": "missing"})

    assert response.status_code == 200
    assert "No results found" in response.text


def test_tmdb_search_reports_missing_token(client, tmdb_mock, monkeypatch):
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
def test_tmdb_search_reports_api_and_response_errors(client, tmdb_mock, api_response):
    _, responses = tmdb_mock
    responses.append(api_response)

    response = client.get("/tmdb", params={"q": "movie"})

    assert response.status_code == 502
    assert "TMDB search is unavailable" in response.text
    assert "No results found" not in response.text


def test_tmdb_search_reports_timeouts(client, monkeypatch):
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
def test_tmdb_rejects_out_of_range_pages(client, tmdb_mock, page):
    requests, _ = tmdb_mock

    response = client.get("/tmdb", params={"q": "movie", "page": page})

    assert response.status_code == 422
    assert not requests
