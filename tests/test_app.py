from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Settings, get_settings
from app.db.seed import build_user, main
from app.main import MAX_BODY_BYTES, app


def test_status(client: TestClient) -> None:
    response = client.get("/api/v1/status")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": get_settings().db_engine}


def test_status_returns_503_when_the_database_is_down(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    async def ping() -> bool:
        return False

    monkeypatch.setattr(app.state.database, "ping", ping)
    response = client.get("/api/v1/status")
    assert response.status_code == 503
    assert response.json()["status"] == "error"


def test_static_files_and_docs(client: TestClient) -> None:
    for path in ("/static/index.html", "/static/logo.svg", "/docs", "/redoc"):
        assert client.get(path).status_code == 200


def test_openapi_metadata(client: TestClient) -> None:
    info = client.get("/api/v1/openapi.json").json()["info"]
    assert {"title", "summary", "description", "version", "termsOfService", "contact", "license"} <= set(info)
    assert info["x-logo"]["url"] == "/static/logo.svg"


def test_openapi_documents_every_method() -> None:
    schema = app.openapi()
    assert [tag["name"] for tag in schema["tags"]] == ["Health", "Auth", "Items"]
    assert "OAuth2PasswordBearer" in schema["components"]["securitySchemes"]
    assert set(schema["paths"]["/api/v1/items/{item_id}"]) == {"get", "head", "put", "delete"}
    assert schema["openapi"] == "3.2.0"
    assert "requestBody" in schema["paths"]["/api/v1/items/search"]["query"]
    assert "ItemSearch" in schema["components"]["schemas"]


def test_config_errors_do_not_reveal_the_secret() -> None:
    with pytest.raises(ValueError) as error:
        Settings(secret_key="too-short")
    assert "too-short" not in str(error.value)


def test_seed_rejects_unknown_engine(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as error:
        main(["oracle"])
    assert error.value.code == 1
    assert "oracle" in capsys.readouterr().out


def test_rejects_large_bodies_before_reading_them(client: TestClient) -> None:
    def chunks() -> Iterator[bytes]:
        for _ in range(MAX_BODY_BYTES // 1024 + 1):
            yield b" " * 1024

    headers = {"Content-Type": "application/json"}
    for path in ("/api/v1/items", "/api/v1/auth/register"):
        assert client.post(path, content=b" " * (MAX_BODY_BYTES + 1), headers=headers).status_code == 413
        # without Content-Length
        assert client.post(path, content=chunks(), headers=headers).status_code == 413
    form = {"username": "admin", "password": "x" * MAX_BODY_BYTES}
    assert client.post("/api/v1/auth/token", data=form).status_code == 413


@pytest.mark.parametrize("password", [None, SecretStr("1"), SecretStr("1" * 20)])
def test_seed_rejects_weak_passwords(password: SecretStr | None) -> None:
    with pytest.raises(ValueError, match="SEED_ADMIN_PASSWORD"):
        build_user("admin", password)


def test_security_headers(client: TestClient) -> None:
    for path in ("/static/index.html", "/api/v1/status", "/api/v1/items", "/missing"):
        headers = client.get(path).headers
        assert headers["X-Content-Type-Options"] == "nosniff"
        assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]
        assert "Strict-Transport-Security" not in headers
    response = client.get("https://testserver/api/v1/status")
    assert "Strict-Transport-Security" in response.headers
    assert response.headers["Cache-Control"] == "no-store"


def test_docs_pin_their_assets(client: TestClient) -> None:
    for path in ("/docs", "/redoc"):
        response = client.get(path)
        assert response.text.count("https://cdn.jsdelivr.net") == response.text.count('integrity="sha384-')
        assert "script-src 'unsafe-inline'" not in response.headers["Content-Security-Policy"]


def test_docs_can_be_disabled(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DOCS_ENABLED", "false")
    get_settings.cache_clear()
    for path in ("/docs", "/redoc", "/api/v1/openapi.json"):
        assert client.get(path).status_code == 404
