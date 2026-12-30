import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.db.seed import main
from app.main import app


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
