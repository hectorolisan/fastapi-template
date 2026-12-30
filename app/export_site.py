"""Export the welcome page and the documentation as a static site, in every language.

Usage: python -m app.export_site <folder>
"""

import json
import shutil
import sys
from html import escape
from pathlib import Path
from typing import Any, get_args

from app.core.headers import HEADERS
from app.core.i18n import Language, translate_schema
from app.main import app
from app.routers.docs import build_redoc, build_swagger_ui

STATIC = Path(__file__).parent / "static"
FAVICON = "logo.svg"
# there is no API behind the site, so nobody should type a password in it
HIDE_LOGIN = "<style>.scheme-container { display: none } .authorization__btn { pointer-events: none }</style>"


def _add_policy(html: str, policy: str) -> str:
    # GitHub Pages cannot send headers, and browsers ignore frame-ancestors in a <meta>
    directives = [d for d in policy.split("; ") if not d.startswith("frame-ancestors")]
    meta = f'<meta http-equiv="Content-Security-Policy" content="{escape("; ".join(directives))}" />'
    return html.replace("<head>", f"<head>\n    {meta}", 1)


def _export_schema(language: Language) -> dict[str, Any]:
    schema: dict[str, Any] = translate_schema(app.openapi(), language)
    schema["info"]["x-logo"]["url"] = FAVICON
    # the last paragraph explains how to log in
    schema["info"]["description"] = schema["info"]["description"].strip().rpartition("\n\n")[0]
    return schema


def export_site(folder: Path) -> None:
    """Write the site in a folder, with relative links so that it works under any path."""
    shutil.copytree(STATIC, folder, dirs_exist_ok=True)
    page = (STATIC / "index.html").read_text(encoding="utf-8")
    for old, new in (
        ('<html lang="es">', '<html lang="es" data-static>'),
        ('href="/docs" data-href="/docs?lang={lang}"', 'href="docs-es.html" data-href="docs-{lang}.html"'),
        ('href="/redoc" data-href="/redoc?lang={lang}"', 'href="redoc-es.html" data-href="redoc-{lang}.html"'),
        (
            'href="/api/v1/openapi.json" data-href="/api/v1/openapi.json?lang={lang}"',
            'href="openapi-es.json" data-href="openapi-{lang}.json"',
        ),
    ):
        if old not in page:
            raise ValueError(f"index.html does not contain {old}")
        page = page.replace(old, new)
    page = _add_policy(page, HEADERS["Content-Security-Policy"])
    (folder / "index.html").write_text(page, encoding="utf-8")

    for language in get_args(Language):
        schema_url = f"openapi-{language}.json"
        schema = json.dumps(_export_schema(language), ensure_ascii=False)
        (folder / schema_url).write_text(schema, encoding="utf-8")
        swagger = build_swagger_ui(app.title, schema_url, FAVICON, {"supportedSubmitMethods": []})
        redoc = build_redoc(app.title, schema_url, FAVICON)
        for name, response, extra in (("docs", swagger, HIDE_LOGIN), ("redoc", redoc, "")):
            html = _add_policy(bytes(response.body).decode(), response.headers["Content-Security-Policy"])
            (folder / f"{name}-{language}.html").write_text(
                html.replace("</head>", f"{extra}</head>", 1), encoding="utf-8"
            )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    export_site(Path(sys.argv[1]))
