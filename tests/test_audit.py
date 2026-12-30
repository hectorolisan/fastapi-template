import json

import pytest
from fastapi.testclient import TestClient

from tests.conftest import PASSWORD, Headers, login


def test_security_events_are_logged(client: TestClient, admin: Headers, caplog: pytest.LogCaptureFixture) -> None:
    login(client, "admin")
    forged = 'x\n{"event": "login"}'
    client.post("/api/v1/auth/token", data={"username": "admin", "password": "wrong-secret"})
    client.post("/api/v1/auth/token", data={"username": forged, "password": PASSWORD})
    client.get("/api/v1/items")
    client.delete("/api/v1/items/item-003", headers=admin)
    client.post("/api/v1/auth/logout", headers=admin)

    messages = [record.message for record in caplog.records if record.name == "app.security"]
    events = [json.loads(message) for message in messages]
    assert [(event["event"], event["user"]) for event in events] == [
        ("login", "admin"),
        ("unauthenticated", "admin"),
        ("unauthenticated", forged),
        ("unauthenticated", None),
        ("forbidden", "user-admin"),
        ("logout", "user-admin"),
    ]
    assert all("\n" not in message for message in messages)
    for secret in (PASSWORD, "wrong-secret", admin["Authorization"].removeprefix("Bearer ")):
        assert secret not in "".join(messages)
