import asyncio
import os
from collections.abc import Iterator
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient

from app.core.config import get_settings
from app.core.rate_limit import account_limiter, ip_account_limiter, login_limiter, register_limiter
from app.core.security import pwd_context
from app.db.seed import seed
from app.main import app

PASSWORD = "only-for-the-tests"
Headers = dict[str, str]


@pytest.fixture(params=["sqlite", "mongodb"])
def client(
    request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    """Client on a freshly seeded database, once per engine."""
    mongodb_url = os.environ.get("TEST_MONGODB_URL")
    if request.param == "mongodb" and not mongodb_url:
        pytest.skip("TEST_MONGODB_URL is not set")
    database = f"test_{uuid4().hex}"
    monkeypatch.setenv("DB_ENGINE", request.param)
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path_factory.mktemp("db") / "app.db"))
    monkeypatch.setenv("MONGODB_URL", mongodb_url or "")
    monkeypatch.setenv("MONGODB_DATABASE", database)
    monkeypatch.setenv("SECRET_KEY", uuid4().hex)
    monkeypatch.setenv("SEED_ADMIN_PASSWORD", PASSWORD)
    monkeypatch.setenv("SEED_DEMO_PASSWORD", PASSWORD)
    get_settings.cache_clear()
    for limiter in (login_limiter, register_limiter, ip_account_limiter, account_limiter):
        limiter.reset()
    # lowest bcrypt cost, to keep the suite fast
    pwd_context.update(bcrypt__rounds=4)
    asyncio.run(seed(get_settings()))
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        get_settings.cache_clear()
        if request.param == "mongodb":
            with MongoClient[dict[str, object]](mongodb_url) as mongo:
                mongo.drop_database(database)


def login(client: TestClient, username: str) -> Headers:
    """Return the auth header of a user."""
    response = client.post("/api/v1/auth/token", data={"username": username, "password": PASSWORD})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def admin(client: TestClient) -> Headers:
    """Auth header of admin, owner of item-001 and item-002."""
    return login(client, "admin")
