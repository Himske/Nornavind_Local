# Repository instructions

## Project

- This is `nornavind-local`, a local network media application.
- The project is currently a small Python application; preserve and extend the existing code rather than introducing a new application structure without need.
- Use Python 3.13 or newer.
- Package and dependency metadata is in `pyproject.toml`; the locked environment is in `uv.lock`.

## Tech stack

- FastAPI for HTTP APIs.
- Uvicorn for local serving.
- SQLAlchemy with Alembic for database access and migrations.
- Pydantic is expected to support FastAPI request and response validation.
- pytest for tests.
- Ruff for linting and formatting.
- python-dotenv for environment configuration.
- httpx for HTTP client code and test clients.

## Development conventions

- Use `uv` for dependency management and commands.
- Run `uv sync` after dependency changes.
- Use type hints for public functions and API models.
- Keep modules focused and avoid circular imports.
- Prefer FastAPI dependency injection for configuration, database sessions, and external services.
- Keep application configuration in environment variables; load them through python-dotenv or FastAPI-compatible settings where appropriate.
- Never commit `.env` files or secrets. `.env` and `.venv` are intentionally ignored.
- Do not edit or vendor files under `.venv`.
- Follow the Ruff configuration in `pyproject.toml`, including the 119-character line length.
- Add or update pytest coverage for behavioral changes and new API behavior.
- Use descriptive test names that state the behavior being verified.

## Common commands

- Install/sync dependencies: `uv sync`
- Run the current entry point: `uv run uvicorn app.main:app --reload`
- Run tests: `uv run pytest`
- Lint: `uv run ruff check .`
- Format: `uv run ruff format .`

## Change guidance

- Inspect neighboring code and existing project conventions before introducing a new pattern.
- Make focused changes and avoid unrelated cleanup.
- Update `pyproject.toml` and `uv.lock` together when dependencies change.
- Keep README setup or usage instructions accurate when changing startup or environment behavior.
- Before finishing, run the smallest relevant test/lint commands and report any failures explicitly.
