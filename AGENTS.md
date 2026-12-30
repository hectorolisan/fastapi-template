# AGENTS.md

This file provides guidance to coding agents when working with code in this repository.

## Project

FastAPI template with OAuth2 + JWT auth and two interchangeable databases, SQLite and MongoDB. Both store the same `User` and `Item` data. Everything that a user of the API reads (error messages, docstrings of endpoints and schemas, metadata and welcome page) is in Spanish, with an English translation. The rest is in English: code, comments, internal docstrings, README and commits. The terminal messages of the seed are only in Spanish.

## Commands

Use the virtual environment in `.venv`.

- `pip install -r requirements-dev.txt`: install everything
- `python -m app.db.seed [sqlite] [mongodb]`: insert the example data, in both databases by default
- `uvicorn app.main:app --reload`: development server on port 8000
- `ruff check .` and `ruff format .`: lint and format
- `mypy`: strict type checking
- `pytest`: tests. The MongoDB half is skipped unless `TEST_MONGODB_URL` is set
- `python -m app.export_site site`: static site for GitHub Pages in `site/`, which is not versioned
- `docker compose up -d mongo`: local MongoDB, with the passwords from `.env`. Its user `api` cannot create test databases: run the tests against a disposable `mongo` container

CI (`.github/workflows/ci.yml`) runs `pip-audit`, lint, format check, mypy and the tests on both databases, on each change and every Monday. There is no Dependabot: dependencies are updated by hand.

Edit only `requirements.in` and `requirements-dev.in`. `requirements*.txt` are generated with the `uv pip compile` commands of the README, first `requirements.txt`. They lock every package with its hash and skip versions published less than a day ago.

Docker images are pinned by digest in `Dockerfile`, `compose.yaml` and `ci.yml`. Get a new digest with `docker buildx imagetools inspect <image>`.

## Architecture

- **Databases**: routers only use the abstract `Database` from `app/db/base.py`, through `DatabaseDep`. `create_database()` in `app/db/__init__.py` picks the implementation, and `lifespan` in `app/main.py` opens it. Any change to a repository goes in both `sqlite_db.py` and `mongo_db.py`, with the same results.
- **IDs** are strings (UUID, or `item-001` in the seed), never MongoDB `ObjectId`.
- **Injection**: request schemas use `extra="forbid"` and typed fields, so MongoDB operators never reach a query. SQL goes through SQLAlchemy expressions, never through concatenated strings. Escape user text before `$regex` or `LIKE`.
- **Search** ignores case, accented letters included. SQLite needs the custom `lower()` registered on each connection.
- **Auth**: `app/core/security.py`. The token `sub` is the user ID. bcrypt runs in a thread, and a login with an unknown user takes as long as a real one.
- **Revocation**: logout stores the token `jti` in `revoked_tokens` until it expires. The `pwd` claim depends on the password hash, so a password change cancels every previous token.
- **Security log**: `log_event()` in `app/core/audit.py`. Responses with 401, 403 and 429 are logged by the handler in `app/main.py`; log new sensitive actions explicitly. Never log passwords or tokens.
- **Rate limiting**: `app/core/rate_limit.py`, by IP (by /64 in IPv6), plus failed logins by account. It is in memory, so each process counts on its own. The `client` fixture resets it.
- **Validation errors**: the handler in `app/main.py` returns 400 for malformed JSON and 422 otherwise. It never returns the rejected input, which may be a password.
- **i18n**: the Spanish text is the key in `app/static/locales/en.json`, which the API (`app/core/i18n.py`) and the welcome page (`page.js`) share. Every new or changed error message, endpoint docstring, schema docstring or `data-i18n` text needs its entry. Raise errors in Spanish: the handlers in `app/main.py` translate them.
- **OpenAPI**: `custom_openapi()` adds the logo. The schema is declared as 3.2 because 3.1 has no `QUERY` method, and `SEARCH_BODY` in `routers/items.py` documents its body because FastAPI leaves it out.
- **Docs**: `app/routers/docs.py` serves Swagger UI and ReDoc with exact versions, SRI hashes and their own CSP. Update the version and the hash together.
- **GitHub Pages**: `deploy.yml` publishes the output of `app/export_site.py` after the CI passes on `main`. There is no API behind it: Swagger UI cannot send requests and `data-static` in `<html>` stops the status check. It rewrites the links of `index.html`, so a new link to the API needs its replacement there.
- **`decorators.py`** is shared with other Python projects. `handle_errors` exits the process, so use it only in scripts, never in endpoints.

## Conventions

- Conventional Commits, in English and lowercase, without body.
- Type hints everywhere, Google style docstrings, and comments only to explain why.
- Secrets only in `.env`, which is not versioned. New variables also go in `.env.example` and in the README table.
- Every feature includes its tests, which run on both databases through the `client` fixture.
