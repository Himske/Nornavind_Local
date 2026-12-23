def test_home_page_displays_library_sections(client):
    response = client.get("/")

    assert response.status_code == 200
    assert "Good evening" in response.text
    assert "Continue Watching" in response.text
    assert "Recently Added" in response.text


def test_static_assets_are_available(client):
    response = client.get("/static/folders.js")

    assert response.status_code == 200
    assert "browse-folders" in response.text


def test_movies_page_lists_library_grid(client):
    response = client.get("/movies")

    assert response.status_code == 200
    assert "<h1>Movies</h1>" in response.text
    assert "The Glass Shore" in response.text


def test_movie_detail_page_is_available(client):
    response = client.get("/movies/the-glass-shore")

    assert response.status_code == 200
    assert "Available Files" in response.text


def test_tv_detail_page_lists_episodes(client):
    response = client.get("/tv/northbound")

    assert response.status_code == 200
    assert "Seasons" in response.text
    assert "The Long Night" in response.text


def test_skeleton_section_pages_are_available(client):
    response = client.get("/music")

    assert response.status_code == 200
    assert "Music page skeleton" in response.text


def test_unknown_page_returns_not_found(client):
    response = client.get("/unknown")

    assert response.status_code == 404
    assert "Page not found" in response.text
