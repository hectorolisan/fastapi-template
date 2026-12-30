# FastAPI Template

- REST API template built with `FastAPI`, fully typed and documented
- Interchangeable persistence: `SQLite` or `MongoDB` with the same data model, chosen with `DB_ENGINE`
- `OAuth2` password flow with signed, expiring `JWT` tokens and `bcrypt` password hashing
- Complete CRUD plus the `HEAD` and `QUERY` HTTP methods
- Injection protection: parameterized SQL, strict Pydantic schemas and validated paths and queries
- Logout and password change that revoke the tokens
- Security log in JSON for logins, registrations, password changes and denied requests
- Security headers, including a strict Content Security Policy
- Rate limiting by IP on login and registration
- Only the owner of an item can change or delete it
- Custom OpenAPI schema with metadata, tags, external docs and logo
- API messages, documentation and welcome page in Spanish and English
- Same seed data for both databases
- Error handling with styled terminal messages in the seed script

> Live demo (static preview, without the API): [hectorolisan.github.io/fastapi-template](https://hectorolisan.github.io/fastapi-template/)

![FastAPI Template Cover](public/cover.webp)

## Requirements

- Python 3.13 or newer
- `pip` (Python package manager)
- MongoDB, only for `DB_ENGINE=mongodb` (`compose.yaml` includes it)

## Installation

1. Clone the repository or download the project files.

```bash
git clone git@github.com:hectorOliSan/fastapi-template.git
```

2. Create a virtual environment:

```bash
python -m venv .venv
```

3. Activate the virtual environment:

```bash
source .venv/bin/activate     # Linux/macOS
.venv\Scripts\activate        # Windows
```

4. Install the dependencies:

```bash
pip install -r requirements.txt
```

5. Copy `.env.example` to `.env` and fill in the empty variables. `MONGO_ROOT_PASSWORD` and `MONGO_API_PASSWORD` are only for Docker Compose:

```bash
cp .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"     # Random value for each one
```

## Configuration

| Variable | Default | Description |
| :--- | :--- | :--- |
| `DB_ENGINE` | `sqlite` | Active database: `sqlite` or `mongodb` |
| `DOCS_ENABLED` | `true` | Serves `/docs`, `/redoc` and the OpenAPI schema |
| `SQLITE_PATH` | `data/app.db` | SQLite file |
| `MONGODB_URL` | `mongodb://localhost:27017` | MongoDB connection URL |
| `MONGO_ROOT_PASSWORD` | Required by Docker Compose | Password of the MongoDB administrator |
| `MONGO_API_PASSWORD` | Required by Docker Compose | Password of the MongoDB user `api` |
| `MONGODB_DATABASE` | `fastapi_template` | MongoDB database name |
| `SECRET_KEY` | Required | Key that signs the tokens, 32 characters or more |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | Token lifetime, up to 1440 |
| `SEED_ADMIN_PASSWORD` | Required by the seed | Password of the example user `admin`, 15 characters or more |
| `SEED_DEMO_PASSWORD` | Required by the seed | Password of the example user `demo`, 15 characters or more |

## Project Structure

```
fastapi-template/
├── app/
│   ├── core/
│   │   ├── audit.py         # Security event log
│   │   ├── config.py        # Settings read from .env
│   │   ├── i18n.py          # Language detection and translations
│   │   ├── headers.py       # Security headers
│   │   ├── rate_limit.py    # Requests allowed per IP
│   │   └── security.py      # OAuth2, JWT and password hashing
│   ├── db/
│   │   ├── __init__.py      # Picks the database from DB_ENGINE
│   │   ├── base.py          # Abstract repositories
│   │   ├── sqlite_db.py     # SQLite implementation
│   │   ├── mongo_db.py      # MongoDB implementation
│   │   └── seed.py          # Script that fills both databases
│   ├── models/
│   │   └── item.py          # Domain classes: User and Item
│   ├── routers/
│   │   ├── auth.py          # Login, logout, registration and password change
│   │   ├── docs.py          # Swagger UI, ReDoc and OpenAPI schema
│   │   ├── health.py        # Healthcheck
│   │   └── items.py         # CRUD, HEAD and QUERY
│   ├── schemas/
│   │   ├── auth.py          # Token and user schemas
│   │   └── item.py          # Item schemas and search filters
│   ├── static/              # Welcome page, styles, fonts, logo and translations
│   ├── export_site.py       # Exports the page and the docs as a static site
│   └── main.py              # App, metadata, custom OpenAPI and static files
├── tests/                   # Pytest suite, run against each database
├── public/                  # README cover
├── decorators.py            # Decorators for error handling and styling
├── requirements.in          # Project dependencies
├── requirements.txt         # Generated: every package with its version and hash
├── requirements-dev.in      # Development tools
├── requirements-dev.txt     # Generated, like requirements.txt
├── pyproject.toml           # Ruff, mypy and pytest configuration
├── docker/
│   └── mongo-init.js        # Creates the MongoDB user of the API
├── Dockerfile
├── compose.yaml             # API and MongoDB
├── .env.example
├── AGENTS.md
├── LICENSE
└── README.md
```

### Dependencies

- `fastapi`: Web framework and automatic documentation
- `uvicorn`: ASGI server
- `pydantic[email]`: Data validation, including emails
- `pydantic-settings`: Settings from environment variables
- `python-multipart`: Form data for the OAuth2 login
- `sqlalchemy[asyncio]` and `aiosqlite`: Async access to SQLite
- `pymongo`: Async access to MongoDB (it replaces the deprecated `motor`)
- `pyjwt`: JWT signing and validation
- `passlib[bcrypt]`: Password hashing
- `rich`: Terminal styling and colors

## Usage

1. Fill the databases with the example data. Running it again only adds what is missing.

```bash
python -m app.db.seed             # Both databases
python -m app.db.seed sqlite      # Only SQLite, if MongoDB is not running
```

2. Start the API:

```bash
uvicorn app.main:app --reload
```

3. Open <http://localhost:8000/docs>, click **Authorize** and log in as `admin` or `demo` with the password from `.env`.

| URL | Content |
| :--- | :--- |
| `/static/index.html` | Welcome page |
| `/docs` | Swagger UI |
| `/redoc` | ReDoc (it does not list `QUERY` operations yet) |
| `/api/v1/openapi.json` | OpenAPI 3.2 schema |

### Docker

```bash
docker compose up -d mongo                              # Only MongoDB, for local development
docker compose up -d --build                            # API and MongoDB
docker compose exec api python -m app.db.seed           # Example data inside the containers
```

Both containers run without root, without extra privileges and with a read-only file system, except for their data. The API connects as `api`, a user that can only read and write its own database. MongoDB creates it the first time it starts, so changing its password in `.env` later has no effect on an existing volume. The port is only open on `localhost`.

## Endpoints

| Method | Path | Description | Success | Errors | Auth |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/status` | API and database healthcheck | `200` | `503` | No |
| `POST` | `/api/v1/auth/register` | Register a user | `201` | `400`, `409`, `422`, `429` | No |
| `POST` | `/api/v1/auth/token` | Get a token (form data) | `200` | `401`, `422`, `429` | No |
| `POST` | `/api/v1/auth/logout` | Revoke the current token | `204` | | Yes |
| `PUT` | `/api/v1/auth/password` | Change your password and revoke all your tokens | `204` | `400`, `422`, `429` | Yes |
| `GET` | `/api/v1/items` | List items with `skip` and `limit` | `200` | `422` | Yes |
| `POST` | `/api/v1/items` | Create an item | `201` | `400`, `422` | Yes |
| `QUERY` | `/api/v1/items/search` | Search with filters in a JSON body | `200` | `400`, `422` | Yes |
| `GET` | `/api/v1/items/{item_id}` | Get an item | `200` | `404`, `422` | Yes |
| `HEAD` | `/api/v1/items/{item_id}` | Check if an item exists (`X-Item-Exists`) | `200` | `404`, `422` | Yes |
| `PUT` | `/api/v1/items/{item_id}` | Replace your own item | `200` | `400`, `403`, `404`, `422` | Yes |
| `DELETE` | `/api/v1/items/{item_id}` | Delete your own item | `204` | `403`, `404`, `422` | Yes |

Malformed JSON returns `400`, invalid data returns `422` and a body over 64 KB returns `413`. Endpoints with auth also return `401` without a valid token and `403` if the user is inactive.

New passwords need 15 characters or more, up to 72 bytes, and cannot be only digits or a repeated text. Usernames and emails are unique and ignore case. The API does not verify that the email belongs to the user.

### Languages

The API answers in Spanish or English according to the `Accept-Language` header, and in Spanish if it asks for neither. `?lang=es` or `?lang=en` in the URL takes priority, also in `/docs` and `/redoc`. The generic validation messages of Pydantic are always in English.

The source texts are in Spanish and `app/static/locales/en.json` translates them. The tests fail if the documentation or the welcome page has a text without a translation.

### Rate limiting

Each IP can make 10 logins or password changes per minute and 10 registrations per hour. Failed logins are also limited per hour: 10 for each IP and account, and 100 for each account. After that, the API returns `429` with a `Retry-After` header. The limits are in `app/core/rate_limit.py`.

- The counts are kept in memory, so each worker process has its own.
- Behind a reverse proxy, set `FORWARDED_ALLOW_IPS` to the IP of the proxy as an environment variable of the server process (not in `.env`, except with Docker Compose). Without it, all clients share the limit of the proxy.

### Security log

The API writes one JSON line per security event to the standard error output, with the user, the IP, the method and the path. It never includes passwords or tokens.

```
2026-12-30 16:00:00,000 INFO app.security {"event": "login", "user": "admin", "ip": "127.0.0.1", "method": "POST", "path": "/api/v1/auth/token"}
```

The events are `login`, `register`, `logout`, `password_changed`, `password_change_failed`, `unauthenticated`, `forbidden` and `rate_limited`. In production, send this output to a log service that the server cannot modify.

### HTTPS

The API does not handle TLS. In production, put it behind a reverse proxy that redirects HTTP to HTTPS and sends `X-Forwarded-Proto`. With `FORWARDED_ALLOW_IPS` set, the API then adds the `Strict-Transport-Security` header.

### Example

```bash
curl -X QUERY http://localhost:8000/api/v1/items/search \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"name": "teclado", "max_price": 100}'
```

## Development

```bash
pip install -r requirements-dev.txt
```

| Command | Action |
| :--- | :--- |
| `ruff check .` | Lint |
| `ruff format .` | Format |
| `mypy` | Strict type checking |
| `pytest` | Tests on SQLite |
| `python -m app.export_site site` | Static site in `site/` |

When the CI passes on `main`, `.github/workflows/deploy.yml` publishes that static site on GitHub Pages: the welcome page, Swagger UI and ReDoc in both languages. GitHub Pages only serves files, so the API itself needs a server that runs Python or Docker. In a repository created from this template, choose **GitHub Actions** in **Settings > Pages > Source** first.

To change a dependency, edit the `.in` file and generate both `.txt` files again with [`uv`](https://docs.astral.sh/uv/):

```bash
uv pip compile requirements.in -o requirements.txt --universal --python-version 3.13 --generate-hashes --exclude-newer "1 day" --custom-compile-command "see AGENTS.md"
uv pip compile requirements-dev.in -o requirements-dev.txt --universal --python-version 3.13 --generate-hashes --exclude-newer "1 day" --custom-compile-command "see AGENTS.md"
```

The tests also run on MongoDB when `TEST_MONGODB_URL` is set, and each one uses a temporary database that it deletes at the end. Use a disposable server, because the user `api` cannot create databases:

```bash
docker run --rm -d -p 27018:27017 mongo:8
TEST_MONGODB_URL=mongodb://localhost:27018 pytest
```

---

Developed by Héctor Olivares Sánchez.
