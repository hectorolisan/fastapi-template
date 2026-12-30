import re
from pathlib import Path
from typing import Any

import pytest
from fastapi import Request
from fastapi.testclient import TestClient

from app.core.i18n import ENGLISH, get_language
from app.main import app
from tests.conftest import Headers

# FastAPI writes these in English
UNTRANSLATED = {"Successful Response", "Validation Error"}


def texts(node: Any) -> set[str]:
    if isinstance(node, list):
        return set().union(*map(texts, node))
    if isinstance(node, dict):
        own = {v for k, v in node.items() if k in ("summary", "description") and isinstance(v, str)}
        return own.union(*map(texts, node.values()))
    return set()


@pytest.mark.parametrize(
    ("query", "header", "expected"),
    [
        ("", "", "es"),
        ("", "en-US,en;q=0.9", "en"),
        ("", "fr,en;q=0.5,es;q=0.8", "es"),
        ("", "en;q=0,fr", "es"),
        ("", "en;q=x", "es"),
        ("lang=en", "es", "en"),
        ("lang=xx", "en", "en"),
    ],
)
def test_language(query: str, header: str, expected: str) -> None:
    scope = {"type": "http", "query_string": query.encode(), "headers": [(b"accept-language", header.encode())]}
    assert get_language(Request(scope)) == expected


def test_every_documented_text_has_a_translation() -> None:
    assert texts(app.openapi()) - UNTRANSLATED - set(ENGLISH) == set()


def test_every_text_of_the_page_has_a_translation() -> None:
    page = Path("app/static/index.html").read_text(encoding="utf-8")
    marked = {" ".join(text.split()) for text in re.findall(r"<[^>]* data-i18n>([^<]+)<", page)}
    script = Path("app/static/page.js").read_text(encoding="utf-8")
    assert len(marked) > 10
    assert (marked | set(re.findall(r'translate\("([^"]+)"\)', script))) - set(ENGLISH) == set()


def test_documentation_language(client: TestClient) -> None:
    for query, summary in (("", "Listar artículos"), ("?lang=en", "List items")):
        schema = client.get(f"/api/v1/openapi.json{query}").json()
        assert schema["paths"]["/api/v1/items"]["get"]["summary"] == summary
        # the property called "description" is not a text to translate
        assert "description" in schema["components"]["schemas"]["ItemCreate"]["properties"]
    assert "openapi.json?lang=en" in client.get("/docs", headers={"Accept-Language": "en"}).text


def test_errors_language(client: TestClient, admin: Headers) -> None:
    english = admin | {"Accept-Language": "en"}
    user = {"username": "admin", "email": "x@example.com", "password": "short"}
    responses = [
        client.get("/api/v1/items/item-999", headers=english),
        client.delete("/api/v1/items/item-003", headers=english),
        client.get("/api/v1/items", headers={"Authorization": "Bearer x", "Accept-Language": "en"}),
        client.post("/api/v1/auth/register", json=user | {"password": "long-enough-secret"}, headers=english),
    ]
    assert [response.json()["detail"] for response in responses] == [
        "Item not found",
        "The item belongs to another user",
        "Invalid credentials",
        "The username or the email is already in use",
    ]
    assert responses[0].headers["Content-Language"] == "en"
    assert responses[2].headers["WWW-Authenticate"] == "Bearer"
    for password in ("short", "x" * 16, "ab-" * 30 + "c"):
        weak = client.post("/api/v1/auth/register", json=user | {"password": password}, headers=english)
        assert weak.json()["detail"][0]["msg"].startswith("The password")
    search = client.request("QUERY", "/api/v1/items/search", json={"min_price": 2, "max_price": 1}, headers=english)
    assert search.json()["detail"][0]["msg"] == "min_price cannot be greater than max_price"
    assert client.get("/api/v1/items/item-999", headers=admin).json()["detail"] == "Artículo no encontrado"
