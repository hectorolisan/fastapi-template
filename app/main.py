import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from app.core.audit import log_event
from app.core.config import get_settings
from app.core.headers import add_security_headers
from app.core.i18n import get_language, translate
from app.db import create_database
from app.routers import auth, docs, health, items

API_PREFIX = "/api/v1"
MAX_BODY_BYTES = 64 * 1024
REPOSITORY_URL = "https://github.com/hectorolisan/fastapi-template"

DESCRIPTION = """
Plantilla de **FastAPI** con autenticación **OAuth2 + JWT** y persistencia intercambiable.

* **SQLite** o **MongoDB** con el mismo modelo de datos, según `DB_ENGINE`.
* **CRUD** completo de artículos, además de los métodos `HEAD` y `QUERY`.

Para probar los endpoints protegidos, pulsa **Authorize** e inicia sesión.
"""

TAGS_METADATA: list[dict[str, Any]] = [
    {"name": "Health", "description": "Estado de la API y de la base de datos activa."},
    {
        "name": "Auth",
        "description": "Registro de usuarios y tokens de acceso.",
        "externalDocs": {
            "description": "OAuth2 con JWT en FastAPI",
            "url": "https://fastapi.tiangolo.com/es/tutorial/security/oauth2-jwt/",
        },
    },
    {
        "name": "Items",
        "description": "Gestión de artículos. Requiere **token**; solo su dueño los modifica.",
        "externalDocs": {
            "description": "Guía del repositorio",
            "url": f"{REPOSITORY_URL}#endpoints",
        },
    },
]

DENIED = {
    status.HTTP_401_UNAUTHORIZED: "unauthenticated",
    status.HTTP_403_FORBIDDEN: "forbidden",
    status.HTTP_429_TOO_MANY_REQUESTS: "rate_limited",
}

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Open the database when the application starts and close it at the end."""
    database = create_database(get_settings())
    try:
        await database.connect()
        app.state.database = database
        yield
    finally:
        await database.close()


app = FastAPI(
    title="FastAPI Template",
    summary="Plantilla de API con OAuth2, JWT y dos bases de datos intercambiables.",
    version="0.1.0",
    description=DESCRIPTION,
    terms_of_service=f"{REPOSITORY_URL}/blob/main/LICENSE",
    contact={"name": "Héctor Olivares Sánchez", "url": "https://hectorolisan.dev/", "email": "contact@example.com"},
    license_info={"name": "MIT", "identifier": "MIT"},
    openapi_tags=TAGS_METADATA,
    # served by routers/docs.py, which can turn them off and pins their assets
    openapi_url=None,
    docs_url=None,
    redoc_url=None,
    lifespan=lifespan,
    max_body_size=MAX_BODY_BYTES,
)

app.middleware("http")(add_security_headers)


@app.exception_handler(HTTPException)
async def handle_http_error(request: Request, error: HTTPException) -> Response:
    """Log denied requests and answer in the language of the client."""
    if event := DENIED.get(error.status_code):
        log_event(request, event)
    language = get_language(request)
    translated = HTTPException(error.status_code, translate(str(error.detail), language), error.headers)
    response = await http_exception_handler(request, translated)
    response.headers["Content-Language"] = language
    return response


@app.exception_handler(RequestValidationError)
async def handle_validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
    """Return 400 for malformed JSON and 422 for invalid data."""
    errors = error.errors()
    for e in errors:
        # only the messages of this project have a translation, those of Pydantic are always in English
        if e["type"] == "value_error" and "error" in e.get("ctx", {}):
            e["msg"] = translate(str(e["ctx"]["error"]), get_language(request))
    malformed = any(e["type"] == "json_invalid" for e in errors)
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST if malformed else status.HTTP_422_UNPROCESSABLE_CONTENT,
        # the rejected input is left out: it may be a password, or NaN, which JSON cannot encode
        content={"detail": [{"type": e["type"], "loc": e["loc"], "msg": e["msg"]} for e in errors]},
    )


for router in (health.router, auth.router, items.router):
    app.include_router(router, prefix=API_PREFIX)
app.include_router(docs.router)

app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")

# OpenAPI 3.1, the FastAPI default, has no QUERY method: Swagger UI would hide /items/search
app.openapi_version = "3.2.0"
generate_openapi = app.openapi


def custom_openapi() -> dict[str, Any]:
    """Add the logo that ReDoc shows to the OpenAPI schema."""
    # generate_openapi caches its result, so this edits the cached schema
    schema = generate_openapi()
    schema["info"]["x-logo"] = {"url": "/static/logo.svg", "altText": app.title}
    return schema


app.openapi = custom_openapi  # type: ignore[method-assign]
