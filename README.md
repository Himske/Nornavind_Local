# Nornavind Local

A local network media application built with FastAPI.

## Run

```powershell
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000`.

## TMDB search

To search for movies, TV shows, and people, obtain an API Read Access Token from
[TMDB API settings](https://www.themoviedb.org/settings/api). Set `TMDB_READ_ACCESS_TOKEN`
in the environment or in a `.env` file at the project root:

```dotenv
TMDB_READ_ACCESS_TOKEN=your_api_read_access_token
```

Restart the application after changing `.env`, then open **Search TMDB** in the sidebar.
Search terms are sent to TMDB; the access token stays on the server. TMDB's API is
free for non-commercial use subject to its attribution requirements. Search results
include artwork when available; movie and TV results link to a TMDB details page
within the application. Artwork is loaded directly from TMDB.

## Saving media

In the TMDB details form, edit the metadata and use **Browse** to open the native
Windows folder dialog. Select a local folder or an accessible network share; files
are not uploaded or scanned. The dialog opens on the server's desktop, so run the
app in an interactive Windows session and access it from that same computer at
`http://127.0.0.1:8000` or `http://localhost:8000`. Python must include tkinter.
Network shares use the server account's existing access.
The folder picker uses temporary in-memory selections: use a single server process,
and browse again if a selection expires or the server restarts.

Folders are stored as absolute paths. Records created by older versions contain
paths relative to the former `MEDIA_ROOT` and are not automatically converted.
Saving the same TMDB movie or TV show twice is rejected rather than overwriting the
existing entry. Cast, TV seasons, and episodes are fetched from TMDB when saving and
stored with the media. Saving requires an available TMDB connection.

On an existing movie or TV detail page, use **Refresh from TMDB** to load or update
cast and season information. This also populates titles saved before this feature
was added. The existing information is retained if refresh fails; titles with many
seasons may take longer to refresh. Saved text remains available offline, while
artwork still loads from TMDB.
Select an actor in the cast to view their details and linked library titles. Actor
details are fetched from TMDB on first visit, then stored for offline viewing.
Cast entries with TMDB IDs are linked automatically during migration; older cast
entries without IDs must be refreshed to enable those links.
The actor migration requires an online database connection to backfill existing cast.

On a movie details page, **Play movie** opens the video in the Windows default app
for that file type, on the computer running the server. It looks for video files
directly in the saved folder and asks you to choose if there is more than one.
Subfolders and symbolic links are not scanned. Configure a default player that supports
the movie's video and audio codecs, including DTS if needed. Older relative folder
paths must be replaced with absolute paths before playback.

The app stores records in `nornavind.db` by default. To use another database, set
`DATABASE_URL` to a SQLAlchemy URL and run `uv run alembic upgrade head` before
starting the app. Run that command again after pulling new migrations. The home,
movies, and TV pages display saved media. Watch history, TV playback, and automatic
file scanning are not yet available.

The application has no authentication. Run it only on a trusted network: anyone
with access can view saved media and folder paths or save media records. The native
picker and desktop playback accept requests only from the local computer.

## Development

Application code, templates, and static assets are in `app`; tests are in `tests`.
The application package separates configuration, database access, models, routers,
schemas, and services. Alembic migrations remain in `alembic`.

```powershell
uv run pytest
uv run ruff check .
uv run ruff format .
```