import os

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import folders
from app.services.folders import FolderError, resolve_folder
from tests.helpers import choose_folder, load_media_form, media_form_data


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
