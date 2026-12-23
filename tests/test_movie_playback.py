import os

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import pages
from app.services import playback
from tests.helpers import add_media


def test_single_movie_opens_in_default_player(library_client, tmp_path, monkeypatch):
    client, engine, _, _ = library_client
    folder = tmp_path / "movie"
    folder.mkdir()
    movie = folder / "Movie & extras.MP4"
    movie.write_bytes(b"movie")
    (folder / "notes.txt").write_text("not a video")
    movie_id = add_media(engine, "movie", 1, "Movie <Title>", folder=str(folder))
    opened = []
    monkeypatch.setattr(pages, "open_in_default_player", opened.append)

    detail = client.get(f"/movies/{movie_id}")
    assert f'action="/movies/{movie_id}/play"' in detail.text
    assert "Play movie" in detail.text
    response = client.post(f"/movies/{movie_id}/play", data={"csrf_token": client.cookies["media_form_csrf"]})

    assert response.status_code == 200
    assert "Movie &lt;Title&gt;" in response.text
    assert "default player" in response.text
    assert opened == [movie]


def test_multiple_videos_require_choice_before_opening(library_client, tmp_path, monkeypatch):
    client, engine, _, _ = library_client
    (tmp_path / "B.mkv").write_bytes(b"second")
    chosen = tmp_path / "A & cut.mp4"
    chosen.write_bytes(b"first")
    movie_id = add_media(engine, "movie", 1, "Movie", folder=str(tmp_path))
    opened = []
    monkeypatch.setattr(pages, "open_in_default_player", opened.append)
    client.get(f"/movies/{movie_id}")
    token = client.cookies["media_form_csrf"]

    chooser = client.post(f"/movies/{movie_id}/play", data={"csrf_token": token})
    assert chooser.status_code == 200
    assert "Choose a video file" in chooser.text
    assert "A &amp; cut.mp4" in chooser.text and "B.mkv" in chooser.text
    assert chooser.text.index("A &amp; cut.mp4") < chooser.text.index("B.mkv")
    assert not opened
    response = client.post(f"/movies/{movie_id}/play", data={"csrf_token": token, "file": "A & cut.mp4"})
    assert response.status_code == 200
    assert opened == [chosen]


def test_playback_requires_local_request_and_csrf(library_client, tmp_path, monkeypatch):
    client, engine, _, _ = library_client
    (tmp_path / "movie.mp4").write_bytes(b"movie")
    movie_id = add_media(engine, "movie", 1, "Movie", folder=str(tmp_path))
    opened = []
    monkeypatch.setattr(pages, "open_in_default_player", opened.append)
    client.get(f"/movies/{movie_id}")
    token = client.cookies["media_form_csrf"]

    assert client.get(f"/movies/{movie_id}/play").status_code == 405
    assert client.post(f"/movies/{movie_id}/play").status_code == 403
    assert client.post(f"/movies/{movie_id}/play", data={"csrf_token": "wrong"}).status_code == 403
    assert (
        client.post(
            f"/movies/{movie_id}/play", data={"csrf_token": token}, headers={"Host": "untrusted.example"}
        ).status_code
        == 403
    )
    with TestClient(app, base_url="http://localhost", client=("192.0.2.1", 50000)) as remote_client:
        remote_client.cookies.set("media_form_csrf", token)
        response = remote_client.post(f"/movies/{movie_id}/play", data={"csrf_token": token})
    assert response.status_code == 403
    assert "only available from this computer" in response.text
    assert not opened


def test_player_reports_missing_folder_no_videos_and_legacy_path(library_client, tmp_path):
    client, engine, _, _ = library_client
    empty = tmp_path / "empty"
    empty.mkdir()
    (empty / "readme.txt").write_text("not a video")
    movie_id = add_media(engine, "movie", 1, "Empty movie", folder=str(empty))
    missing_id = add_media(engine, "movie", 2, "Missing folder", folder=str(tmp_path / "missing"))
    legacy_id = add_media(engine, "movie", 3, "Legacy folder", folder="relative-folder")
    client.get(f"/movies/{movie_id}")
    token = client.cookies["media_form_csrf"]

    no_files = client.post(f"/movies/{movie_id}/play", data={"csrf_token": token})
    assert no_files.status_code == 404 and "No video files" in no_files.text
    missing = client.post(f"/movies/{missing_id}/play", data={"csrf_token": token})
    assert missing.status_code == 404 and "media folder is unavailable" in missing.text
    legacy = client.post(f"/movies/{legacy_id}/play", data={"csrf_token": token})
    assert legacy.status_code == 400 and "old relative folder path" in legacy.text


def test_player_rejects_non_movie_and_unlisted_files(library_client, tmp_path, monkeypatch):
    client, engine, _, _ = library_client
    folder = tmp_path / "movie"
    folder.mkdir()
    (folder / "movie.mp4").write_bytes(b"movie")
    (folder / "secret.txt").write_bytes(b"secret")
    (tmp_path / "outside.mp4").write_bytes(b"outside")
    nested = folder / "nested"
    nested.mkdir()
    (nested / "nested.mp4").write_bytes(b"nested")
    movie_id = add_media(engine, "movie", 1, "Movie", folder=str(folder))
    show_id = add_media(engine, "tv", 2, "Show", folder=str(folder))
    opened = []
    monkeypatch.setattr(pages, "open_in_default_player", opened.append)
    client.get(f"/movies/{movie_id}")
    token = client.cookies["media_form_csrf"]

    for path in (f"/movies/{show_id}/play", "/movies/9999/play"):
        assert client.post(path, data={"csrf_token": token, "file": "movie.mp4"}).status_code == 404
    for name in ("../outside.mp4", str(tmp_path / "outside.mp4"), "secret.txt", "nested/nested.mp4"):
        assert client.post(f"/movies/{movie_id}/play", data={"csrf_token": token, "file": name}).status_code == 404
    assert not opened


def test_inaccessible_media_folder_is_reported(library_client, tmp_path, monkeypatch):
    client, engine, _, _ = library_client
    movie_id = add_media(engine, "movie", 1, "Movie", folder=str(tmp_path))
    client.get(f"/movies/{movie_id}")

    def deny_access(_path):
        raise PermissionError("access denied")

    monkeypatch.setattr(playback.os, "scandir", deny_access)
    response = client.post(f"/movies/{movie_id}/play", data={"csrf_token": client.cookies["media_form_csrf"]})
    assert response.status_code == 403 and "media folder is inaccessible" in response.text


def test_player_excludes_symbolic_links(library_client, tmp_path):
    client, engine, _, _ = library_client
    folder = tmp_path / "movie"
    folder.mkdir()
    outside = tmp_path / "outside.mp4"
    outside.write_bytes(b"outside")
    try:
        os.symlink(outside, folder / "linked.mp4")
    except OSError:
        pytest.skip("Creating symlinks is not permitted on this system")
    movie_id = add_media(engine, "movie", 1, "Movie", folder=str(folder))
    client.get(f"/movies/{movie_id}")

    response = client.post(f"/movies/{movie_id}/play", data={"csrf_token": client.cookies["media_form_csrf"]})
    assert response.status_code == 404


@pytest.mark.skipif(os.name != "nt", reason="The default player launch requires Windows")
def test_default_player_uses_windows_file_association(tmp_path, monkeypatch):
    movie = tmp_path / "Movie.mkv"
    opened = []
    monkeypatch.setattr(playback.os, "startfile", opened.append)

    playback.open_in_default_player(movie)
    assert opened == [str(movie)]


@pytest.mark.skipif(os.name != "nt", reason="The default player launch requires Windows")
def test_default_player_launch_failure_is_reported(library_client, tmp_path, monkeypatch):
    client, engine, _, _ = library_client
    (tmp_path / "Movie.mkv").write_bytes(b"movie")
    movie_id = add_media(engine, "movie", 1, "Movie", folder=str(tmp_path))
    client.get(f"/movies/{movie_id}")

    def fail(_path):
        raise OSError("no associated application")

    monkeypatch.setattr(playback.os, "startfile", fail)
    response = client.post(f"/movies/{movie_id}/play", data={"csrf_token": client.cookies["media_form_csrf"]})
    assert response.status_code == 503
    assert "Check your default media player" in response.text
