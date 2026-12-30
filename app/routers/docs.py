import re
from base64 import b64encode
from hashlib import sha256
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html
from fastapi.responses import HTMLResponse

from app.core.config import Settings, get_settings
from app.core.i18n import LanguageDep, translate_schema

OPENAPI_URL = "/api/v1/openapi.json"
FAVICON_URL = "/static/logo.svg"

# Exact versions with their hash: the browser rejects a file that changes on the CDN.
# New hash: curl -s <url> | openssl dgst -sha384 -binary | base64
SWAGGER_JS = "https://cdn.jsdelivr.net/npm/swagger-ui-dist@5.36.0/swagger-ui-bundle.js"
SWAGGER_CSS = "https://cdn.jsdelivr.net/npm/swagger-ui-dist@5.36.0/swagger-ui.css"
REDOC_JS = "https://cdn.jsdelivr.net/npm/redoc@2.5.4/bundles/redoc.standalone.js"
INTEGRITY = {
    SWAGGER_JS: "sha384-fUpRgC19yPykTqzdrUbdAg8NTiu16NEKf9U12J+IJWCg8/1mEI8f2+PEIz60Wyd+",
    SWAGGER_CSS: "sha384-z/AtSaOHGn5MJ5auAHXUypohywlIWLBZo1jeGmhdpVIbCnFhxAH92cwdV41oyINc",
    REDOC_JS: "sha384-w447zOpYfw/1Tv/5AK9NfHTlQIqE3RVR6KY62jCyy9zNDgO64cMwGGP1Fj0zJVf5",
}


def require_docs(settings: Annotated[Settings, Depends(get_settings)]) -> None:
    """Hide the documentation if `DOCS_ENABLED` is `false`.

    Raises:
        HTTPException: 404 if the documentation is disabled.
    """
    if not settings.docs_enabled:
        raise HTTPException(status.HTTP_404_NOT_FOUND)


router = APIRouter(include_in_schema=False, dependencies=[Depends(require_docs)])


def _secure(page: HTMLResponse) -> HTMLResponse:
    html = bytes(page.body).decode()
    for url, integrity in INTEGRITY.items():
        html = html.replace(f'"{url}"', f'"{url}" integrity="{integrity}" crossorigin="anonymous"')
    inline = [
        b64encode(sha256(s.encode()).digest()).decode() for s in re.findall(r"<script>(.*?)</script>", html, re.S)
    ]
    scripts = " ".join([SWAGGER_JS, REDOC_JS, *(f"'sha256-{digest}'" for digest in inline)])
    policy = (
        f"default-src 'none'; script-src {scripts}; style-src {SWAGGER_CSS} 'unsafe-inline'; "
        "img-src 'self' data:; connect-src 'self'; worker-src blob:; base-uri 'none'; form-action 'none'; "
        "frame-ancestors 'none'"
    )
    return HTMLResponse(html, headers={"Content-Security-Policy": policy})


def build_swagger_ui(
    title: str, openapi_url: str, favicon_url: str, parameters: dict[str, Any] | None = None
) -> HTMLResponse:
    """Create the Swagger UI page, with its security policy."""
    return _secure(
        get_swagger_ui_html(
            openapi_url=openapi_url,
            title=f"{title} - Swagger UI",
            swagger_js_url=SWAGGER_JS,
            swagger_css_url=SWAGGER_CSS,
            swagger_favicon_url=favicon_url,
            swagger_ui_parameters=parameters,
        )
    )


def build_redoc(title: str, openapi_url: str, favicon_url: str) -> HTMLResponse:
    """Create the ReDoc page, with its security policy."""
    return _secure(
        get_redoc_html(
            openapi_url=openapi_url,
            title=f"{title} - ReDoc",
            redoc_js_url=REDOC_JS,
            redoc_favicon_url=favicon_url,
            with_google_fonts=False,
        )
    )


@router.get(OPENAPI_URL)
async def get_openapi_schema(request: Request, language: LanguageDep) -> dict[str, Any]:
    """Return the OpenAPI schema in the language of the client."""
    schema: dict[str, Any] = translate_schema(request.app.openapi(), language)
    return schema


@router.get("/docs")
async def get_swagger_ui(request: Request, language: LanguageDep) -> HTMLResponse:
    """Show Swagger UI."""
    return build_swagger_ui(request.app.title, f"{OPENAPI_URL}?lang={language}", FAVICON_URL)


@router.get("/redoc")
async def get_redoc(request: Request, language: LanguageDep) -> HTMLResponse:
    """Show ReDoc."""
    return build_redoc(request.app.title, f"{OPENAPI_URL}?lang={language}", FAVICON_URL)
