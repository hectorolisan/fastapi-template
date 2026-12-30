import asyncio

import pytest
from fastapi import HTTPException, Request
from fastapi.testclient import TestClient

from app.core.rate_limit import RateLimiter, login_limiter
from tests.conftest import PASSWORD


def allowed(limiter: RateLimiter, host: str) -> bool:
    try:
        asyncio.run(limiter(Request({"type": "http", "client": (host, 1)})))
    except HTTPException as error:
        assert error.status_code == 429
        return False
    return True


def test_login_limit(client: TestClient) -> None:
    form = {"username": "admin", "password": "wrong"}
    codes = [client.post("/api/v1/auth/token", data=form).status_code for _ in range(11)]
    assert codes == [401] * 10 + [429]
    # the right password does not skip the limit
    blocked = client.post("/api/v1/auth/token", data=form | {"password": PASSWORD})
    assert blocked.status_code == 429
    assert 1 <= int(blocked.headers["Retry-After"]) <= 60
    assert allowed(login_limiter, "203.0.113.9")


def try_login(client: TestClient, password: str) -> int:
    # leave out the limit per minute, to reach the limits per hour
    login_limiter.reset()
    return client.post("/api/v1/auth/token", data={"username": "admin", "password": password}).status_code


def test_failed_logins_limit(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    assert [try_login(client, PASSWORD) for _ in range(12)] == [200] * 12
    for n in range(10):
        # one IP is blocked without affecting the others
        monkeypatch.setattr("app.routers.auth.client_key", lambda _, n=n: f"203.0.113.{n}")
        assert [try_login(client, "wrong") for _ in range(10)] == [401] * 10
        assert try_login(client, PASSWORD) == 429
    monkeypatch.setattr("app.routers.auth.client_key", lambda _: "203.0.113.200")
    assert try_login(client, PASSWORD) == 429


def test_register_limit(client: TestClient) -> None:
    codes = [
        client.post(
            "/api/v1/auth/register", json={"username": f"user-{n}", "email": f"u{n}@example.com", "password": PASSWORD}
        ).status_code
        for n in range(11)
    ]
    assert codes == [201] * 10 + [429]


def test_ipv6_counts_by_network_and_ipv4_by_address() -> None:
    limiter = RateLimiter(limit=1, seconds=60)
    assert allowed(limiter, "2001:db8::1")
    assert not allowed(limiter, "2001:db8::2")
    assert allowed(limiter, "2001:db8:0:1::1")
    assert allowed(limiter, "::ffff:203.0.113.1")
    assert allowed(limiter, "::ffff:203.0.113.2")


def test_limit_ends_with_the_window(monkeypatch: pytest.MonkeyPatch) -> None:
    now = 0.0
    monkeypatch.setattr("app.core.rate_limit.time.monotonic", lambda: now)
    limiter = RateLimiter(limit=1, seconds=60)
    assert allowed(limiter, "203.0.113.1")
    now = 59.0
    assert not allowed(limiter, "203.0.113.1")
    now = 60.0
    assert allowed(limiter, "203.0.113.1")
