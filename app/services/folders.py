import os
import secrets
import threading
import time
from pathlib import Path

LOCATION_LIFETIME = 15 * 60
MAX_LOCATIONS = 10000


class FolderError(Exception):
    def __init__(self, message: str, status_code: int) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def choose_native_folder() -> str:
    if os.name != "nt":
        raise FolderError("The native folder picker is only available on Windows.", 503)
    try:
        import tkinter
        from tkinter import filedialog
    except ImportError as exc:
        raise FolderError("The native folder picker requires Python's tkinter module.", 503) from exc

    try:
        root = tkinter.Tk()
        try:
            root.withdraw()
            root.attributes("-topmost", True)
            return filedialog.askdirectory(parent=root, title="Select media folder", mustexist=True)
        finally:
            root.destroy()
    except tkinter.TclError as exc:
        raise FolderError("Unable to open the native folder picker on the server desktop.", 503) from exc


def resolve_folder(path: str) -> str:
    try:
        resolved = Path(path).resolve(strict=True)
        if not resolved.is_dir():
            raise FolderError("The selected folder is not a directory.", 400)
    except PermissionError as exc:
        raise FolderError("The selected folder is inaccessible.", 403) from exc
    except (OSError, RuntimeError) as exc:
        raise FolderError("The selected folder is unavailable.", 400) from exc
    return str(resolved)


class FolderPicker:
    def __init__(self) -> None:
        self._locations: dict[str, tuple[str, float]] = {}
        self._lock = threading.Lock()
        self._dialog_lock = threading.Lock()

    def choose(self) -> dict[str, str] | None:
        if not self._dialog_lock.acquire(blocking=False):
            raise FolderError("A folder picker is already open on this computer.", 409)
        try:
            path = choose_native_folder()
            if not path:
                return None
            path = resolve_folder(path)
            with self._lock:
                now = time.monotonic()
                expired = [token for token, (_, expiry) in self._locations.items() if expiry <= now]
                for token in expired:
                    del self._locations[token]
                if len(self._locations) >= MAX_LOCATIONS:
                    raise FolderError("Too many folder selections are open. Try again later.", 503)
                token = secrets.token_urlsafe(24)
                while token in self._locations:
                    token = secrets.token_urlsafe(24)
                self._locations[token] = (path, now + LOCATION_LIFETIME)
            return {"path": path, "token": token}
        finally:
            self._dialog_lock.release()

    def selected_folder(self, token: str) -> str:
        with self._lock:
            entry = self._locations.get(token)
            now = time.monotonic()
            if entry is None or entry[1] <= now:
                self._locations.pop(token, None)
                raise FolderError("This selection expired. Browse for the folder again.", 410)
            self._locations[token] = (entry[0], now + LOCATION_LIFETIME)
        return resolve_folder(entry[0])


folder_picker = FolderPicker()


def get_folder_picker() -> FolderPicker:
    return folder_picker
