import asyncio
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.db import create_database
from app.models.item import User
from tests.conftest import PASSWORD, login

NEW_USER = {"username": "nuevo", "email": "nuevo@example.com", "password": PASSWORD}


def sign(payload: dict[str, object], key: str | None = None) -> str:
    return jwt.encode(payload, key or get_settings().secret_key.get_secret_value(), algorithm="HS256")


def test_register_and_login(client: TestClient) -> None:
    response = client.post("/api/v1/auth/register", json=NEW_USER)
    assert response.status_code == 201
    assert set(response.json()) == {"id", "username", "email", "is_active"}
    assert client.get("/api/v1/items", headers=login(client, "nuevo")).status_code == 200


def test_register_rejects_taken_username(client: TestClient) -> None:
    assert client.post("/api/v1/auth/register", json=NEW_USER | {"username": "admin"}).status_code == 409


@pytest.mark.parametrize(
    "change",
    [
        {"username": "a b"},
        {"username": {"$ne": None}},
        {"email": "nope"},
        {"password": "short"},
        {"password": "ñ" * 40},
        {"password": "with-null\0byte"},
        {"is_active": False},
    ],
)
def test_register_rejects_invalid_data(client: TestClient, change: dict[str, object]) -> None:
    response = client.post("/api/v1/auth/register", json=NEW_USER | change)
    assert response.status_code == 422
    assert "input" not in response.json()["detail"][0]


@pytest.mark.parametrize(
    ("username", "password"),
    [("admin", "wrong"), ("nobody", PASSWORD), ("admin", "x" * 100), ("admin", "a\0b"), ("' OR 1=1 --", PASSWORD)],
)
def test_login_rejects_bad_credentials(client: TestClient, username: str, password: str) -> None:
    response = client.post("/api/v1/auth/token", data={"username": username, "password": password})
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_rejects_invalid_tokens(client: TestClient) -> None:
    now = datetime.now(UTC)
    tokens = [
        "garbage",
        sign({"sub": "user-admin", "exp": now - timedelta(minutes=1)}),
        sign({"sub": "user-admin", "exp": now + timedelta(minutes=1)}, key="x" * 32),
        sign({"sub": "user-admin"}),
        sign({"sub": "user-deleted", "exp": now + timedelta(minutes=1)}),
        jwt.encode({"sub": "user-admin", "exp": now + timedelta(minutes=1)}, None, algorithm="none"),
    ]
    for token in tokens:
        assert client.get("/api/v1/items", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_rejects_inactive_user(client: TestClient) -> None:
    async def add_inactive_user() -> None:
        database = create_database(get_settings())
        admin = await database.users.get_by_username("admin")
        assert admin is not None
        await database.users.add(User("user-off", "off", "off@example.com", admin.hashed_password, is_active=False))
        await database.close()

    asyncio.run(add_inactive_user())
    assert client.post("/api/v1/auth/token", data={"username": "off", "password": PASSWORD}).status_code == 401
    token = sign({"sub": "user-off", "exp": datetime.now(UTC) + timedelta(minutes=1)})
    assert client.get("/api/v1/items", headers={"Authorization": f"Bearer {token}"}).status_code == 403
