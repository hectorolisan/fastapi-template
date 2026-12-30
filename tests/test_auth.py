import asyncio
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.security import create_access_token
from app.db import create_database
from app.models.item import User
from tests.conftest import PASSWORD, Headers, login

NEW_USER = {"username": "nuevo", "email": "nuevo@example.com", "password": PASSWORD}


def sign(payload: dict[str, object], key: str | None = None) -> str:
    return jwt.encode(payload, key or get_settings().secret_key.get_secret_value(), algorithm="HS256")


def test_register_and_login(client: TestClient) -> None:
    response = client.post("/api/v1/auth/register", json=NEW_USER)
    assert response.status_code == 201
    assert set(response.json()) == {"id", "username", "email", "is_active"}
    assert client.get("/api/v1/items", headers=login(client, "nuevo")).status_code == 200


@pytest.mark.parametrize(
    "change",
    [{"username": "admin"}, {"username": "ADMIN"}, {"email": "admin@example.com"}, {"email": "Admin@Example.com"}],
)
def test_register_rejects_taken_username_or_email(client: TestClient, change: dict[str, str]) -> None:
    assert client.post("/api/v1/auth/register", json=NEW_USER | change).status_code == 409


def test_username_ignores_case(client: TestClient) -> None:
    created = client.post("/api/v1/auth/register", json=NEW_USER | {"username": "Nuevo"})
    assert created.json()["username"] == "nuevo"
    login(client, "NUEVO")


@pytest.mark.parametrize(
    "change",
    [
        {"username": "a b"},
        {"username": {"$ne": None}},
        {"email": "nope"},
        {"password": "fourteen-chars"},
        {"password": "1234567890123456"},
        {"password": "PasswordPassword"},
        {"password": "ñ" * 40},
        {"password": "with-a-null\0byte-inside"},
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


def test_rejects_invalid_tokens(client: TestClient, admin: Headers) -> None:
    valid = jwt.decode(admin["Authorization"].removeprefix("Bearer "), options={"verify_signature": False})
    assert client.get("/api/v1/items", headers={"Authorization": f"Bearer {sign(valid)}"}).status_code == 200
    tokens = [
        "garbage",
        sign(valid | {"exp": datetime.now(UTC) - timedelta(minutes=1)}),
        sign(valid, key="x" * 32),
        sign(valid | {"sub": "user-demo"}),
        sign(valid | {"sub": "user-deleted"}),
        jwt.encode(valid, None, algorithm="none"),
        *(sign({k: v for k, v in valid.items() if k != claim}) for claim in ("exp", "sub", "jti", "pwd")),
    ]
    for token in tokens:
        assert client.get("/api/v1/items", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_logout_revokes_only_that_token(client: TestClient, admin: Headers) -> None:
    other = login(client, "admin")
    assert client.post("/api/v1/auth/logout", headers=admin).status_code == 204
    assert client.get("/api/v1/items", headers=admin).status_code == 401
    assert client.post("/api/v1/auth/logout", headers=admin).status_code == 401
    assert client.get("/api/v1/items", headers=other).status_code == 200


def test_password_change_revokes_every_token(client: TestClient, admin: Headers) -> None:
    url, new = "/api/v1/auth/password", "another-long-secret"
    other = login(client, "admin")
    wrong = {"current_password": "wrong", "new_password": new}
    assert client.put(url, json=wrong, headers=admin).status_code == 400
    assert client.get("/api/v1/items", headers=admin).status_code == 200
    change = {"current_password": PASSWORD, "new_password": new}
    assert client.put(url, json=change, headers=admin).status_code == 204
    for headers in (admin, other):
        assert client.get("/api/v1/items", headers=headers).status_code == 401
    for password, status in ((PASSWORD, 401), (new, 200)):
        form = {"username": "admin", "password": password}
        assert client.post("/api/v1/auth/token", data=form).status_code == status


def test_rejects_inactive_user(client: TestClient) -> None:
    async def add_inactive_user() -> User:
        database = create_database(get_settings())
        admin = await database.users.get_by_username("admin")
        assert admin is not None
        user = User("user-off", "off", "off@example.com", admin.hashed_password, is_active=False)
        await database.users.add(user)
        await database.close()
        return user

    token = create_access_token(asyncio.run(add_inactive_user()), get_settings())
    assert client.post("/api/v1/auth/token", data={"username": "off", "password": PASSWORD}).status_code == 401
    assert client.get("/api/v1/items", headers={"Authorization": f"Bearer {token}"}).status_code == 403
