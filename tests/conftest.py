import httpx
import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from alembic import command
from app.core.config import get_tmdb_token
from app.database.session import get_db
from app.main import app
from app.services import folders
from app.services.folders import FolderPicker, get_folder_picker
from app.services.tmdb import get_tmdb_client


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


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
