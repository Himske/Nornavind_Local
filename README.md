# Nornavind Local

A local network media application built with FastAPI.

## Run

```powershell
uv sync
uv run uvicorn main:app --reload
```

Open `http://127.0.0.1:8000`.

## Development

```powershell
uv run pytest
uv run ruff check .
uv run ruff format .
```