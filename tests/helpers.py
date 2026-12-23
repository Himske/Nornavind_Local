import httpx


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
