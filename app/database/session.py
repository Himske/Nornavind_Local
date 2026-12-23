import os
from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import PROJECT_ROOT


def database_url() -> str:
    return os.getenv("DATABASE_URL", f"sqlite:///{(PROJECT_ROOT / 'nornavind.db').as_posix()}")


url = database_url()
engine = create_engine(
    url, connect_args={"check_same_thread": False} if make_url(url).get_backend_name() == "sqlite" else {}
)


def get_db() -> Iterator[Session]:
    with Session(engine) as session:
        yield session
