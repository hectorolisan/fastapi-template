import asyncio

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.db.seed import seed
from tests.conftest import Headers

URL = "/api/v1/items"
NEW_ITEM = {"name": "Ratón", "price": 49.99}


def ids(client: TestClient, headers: Headers, filters: dict[str, object]) -> list[str]:
    response = client.request("QUERY", f"{URL}/search", json=filters, headers=headers)
    assert response.status_code == 200
    return [item["id"] for item in response.json()]


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", URL),
        ("POST", URL),
        ("QUERY", f"{URL}/search"),
        ("GET", f"{URL}/item-001"),
        ("HEAD", f"{URL}/item-001"),
        ("PUT", f"{URL}/item-001"),
        ("DELETE", f"{URL}/item-001"),
    ],
)
def test_requires_token(client: TestClient, method: str, path: str) -> None:
    assert client.request(method, path).status_code == 401


def test_seed_is_the_same_in_both_engines_and_runs_twice(client: TestClient, admin: Headers) -> None:
    asyncio.run(seed(get_settings()))
    items = client.get(URL, headers=admin).json()
    assert [tuple(item.values()) for item in items] == [
        ("item-001", "Laptop Pro", "Portátil de alto rendimiento", 1200.50, 21.0, "user-admin"),
        ("item-002", "Teclado Mecánico", "Switches Cherry MX Red", 85.00, 21.0, "user-admin"),
        ("item-003", "Monitor 4K", "Panel IPS 27 pulgadas", 350.99, 21.0, "user-demo"),
    ]


def test_pagination(client: TestClient, admin: Headers) -> None:
    page = client.get(URL, params={"skip": 1, "limit": 1}, headers=admin).json()
    assert [item["id"] for item in page] == ["item-002"]
    for params in ({"skip": -1}, {"skip": 10**30}, {"limit": 0}, {"limit": 101}):
        assert client.get(URL, params=params, headers=admin).status_code == 422


def test_crud(client: TestClient, admin: Headers) -> None:
    created = client.post(URL, json=NEW_ITEM | {"description": "USB"}, headers=admin)
    assert created.status_code == 201
    item = created.json()
    assert item["owner_id"] == "user-admin"
    url = f"{URL}/{item['id']}"
    assert client.get(url, headers=admin).json() == item

    updated = client.put(url, json={"name": "Ratón 2", "price": 60}, headers=admin)
    assert updated.status_code == 200
    assert updated.json() == item | {"name": "Ratón 2", "price": 60.0, "description": None}
    assert client.get(url, headers=admin).json() == updated.json()

    deleted = client.delete(url, headers=admin)
    assert (deleted.status_code, deleted.content) == (204, b"")
    assert client.get(url, headers=admin).status_code == 404


def test_missing_item(client: TestClient, admin: Headers) -> None:
    url = f"{URL}/item-999"
    assert client.get(url, headers=admin).status_code == 404
    assert client.put(url, json=NEW_ITEM, headers=admin).status_code == 404
    assert client.delete(url, headers=admin).status_code == 404


def test_only_the_owner_can_change_an_item(client: TestClient, admin: Headers) -> None:
    url = f"{URL}/item-003"
    assert client.put(url, json=NEW_ITEM, headers=admin).status_code == 403
    assert client.delete(url, headers=admin).status_code == 403
    assert client.get(url, headers=admin).json()["name"] == "Monitor 4K"


def test_head(client: TestClient, admin: Headers) -> None:
    for item_id, status, exists in (("item-001", 200, "true"), ("item-999", 404, "false")):
        response = client.head(f"{URL}/{item_id}", headers=admin)
        assert (response.status_code, response.headers["X-Item-Exists"], response.content) == (status, exists, b"")


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        ({}, ["item-001", "item-002", "item-003"]),
        ({"name": "MECÁNICO"}, ["item-002"]),
        ({"name": "%"}, []),
        ({"name": ".*"}, []),
        ({"min_price": 85, "max_price": 350.99}, ["item-002", "item-003"]),
        ({"owner_id": "user-admin", "min_price": 100}, ["item-001"]),
        ({"skip": 1, "limit": 1}, ["item-002"]),
    ],
)
def test_search(client: TestClient, admin: Headers, filters: dict[str, object], expected: list[str]) -> None:
    assert ids(client, admin, filters) == expected


@pytest.mark.parametrize(
    "filters",
    [
        {"name": {"$ne": None}},
        {"name": "a\0b"},
        {"$where": "1"},
        {"min_price": {"$gt": 0}},
        {"min_price": 2, "max_price": 1},
    ],
)
def test_search_rejects_injection_and_bad_ranges(
    client: TestClient, admin: Headers, filters: dict[str, object]
) -> None:
    assert client.request("QUERY", f"{URL}/search", json=filters, headers=admin).status_code == 422


@pytest.mark.parametrize(
    "body",
    ['{"name": "ab", "price": 1}', '{"name": "abc", "price": 0}', '{"name": "abc", "price": NaN}']
    + [
        r'{"name": "abc\u0000", "price": 1}',
        '{"name": "abc", "price": Infinity}',
        '{"name": "abc", "price": 1, "owner_id": "user-demo"}',
    ],
)
def test_create_rejects_invalid_data(client: TestClient, admin: Headers, body: str) -> None:
    headers = admin | {"Content-Type": "application/json"}
    assert client.post(URL, content=body, headers=headers).status_code == 422


def test_malformed_json_returns_400(client: TestClient, admin: Headers) -> None:
    headers = admin | {"Content-Type": "application/json"}
    assert client.post(URL, content="{", headers=headers).status_code == 400
    assert client.request("QUERY", f"{URL}/search", content="{", headers=headers).status_code == 400


def test_rejects_invalid_item_id(client: TestClient, admin: Headers) -> None:
    for item_id in ("a'b", "$ne", "x" * 37):
        assert client.get(f"{URL}/{item_id}", headers=admin).status_code == 422
