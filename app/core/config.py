import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
APP_DIR = PROJECT_ROOT / "app"

load_dotenv(PROJECT_ROOT / ".env")


def get_tmdb_token() -> str | None:
    return os.getenv("TMDB_READ_ACCESS_TOKEN")
