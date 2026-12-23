import os
from collections.abc import Iterator
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def database_url() -> str:
    return os.getenv("DATABASE_URL", f"sqlite:///{(BASE_DIR / 'nornavind.db').as_posix()}")


url = database_url()
engine = create_engine(
    url, connect_args={"check_same_thread": False} if make_url(url).get_backend_name() == "sqlite" else {}
)


def get_db() -> Iterator[Session]:
    with Session(engine) as session:
        yield session
