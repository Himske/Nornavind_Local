import os
from pathlib import Path

VIDEO_EXTENSIONS = frozenset(
    {".mp4", ".m4v", ".webm", ".ogv", ".ogg", ".mov", ".mkv", ".avi", ".wmv", ".mpg", ".mpeg", ".ts", ".m2ts"}
)


class PlaybackError(Exception):
    def __init__(self, message: str, status_code: int) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def movie_files(folder: str) -> list[str]:
    path = Path(folder)
    if not path.is_absolute():
        raise PlaybackError("This movie has an old relative folder path and cannot be played.", 400)
    try:
        with os.scandir(path) as entries:
            files = [
                entry.name
                for entry in entries
                if Path(entry.name).suffix.lower() in VIDEO_EXTENSIONS and entry.is_file(follow_symlinks=False)
            ]
    except PermissionError as exc:
        raise PlaybackError("The media folder is inaccessible.", 403) from exc
    except OSError as exc:
        raise PlaybackError("The media folder is unavailable.", 404) from exc
    return sorted(files, key=lambda name: (name.casefold(), name))


def movie_file(folder: str, name: str) -> Path:
    if name not in movie_files(folder):
        raise PlaybackError("The selected video file is unavailable.", 404)
    path = Path(folder) / name
    try:
        with path.open("rb"):
            pass
    except PermissionError as exc:
        raise PlaybackError("The selected video file is inaccessible.", 403) from exc
    except OSError as exc:
        raise PlaybackError("The selected video file is unavailable.", 404) from exc
    return path


def open_in_default_player(path: Path) -> None:
    if os.name != "nt":
        raise PlaybackError("Opening the default media player is only supported on Windows.", 503)
    try:
        os.startfile(str(path))
    except OSError as exc:
        raise PlaybackError("Windows could not open this video. Check your default media player.", 503) from exc
