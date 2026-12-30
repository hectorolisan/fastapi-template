import json
import re
from pathlib import Path

import pytest

from app.export_site import export_site


@pytest.fixture(scope="module")
def site(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Static site exported once."""
    folder = tmp_path_factory.mktemp("site")
    export_site(folder)
    return folder


def test_every_link_is_relative_and_exists(site: Path) -> None:
    for page in site.glob("*.html"):
        html = page.read_text(encoding="utf-8")
        links = re.findall(r"""(?:href|src)="([^"]+)"|(?:url: |spec-url=)['"]([^'"]+)""", html)
        local = [a or b for a, b in links if not (a or b).startswith(("https://", "?"))]
        assert local
        for link in local:
            for language in ("es", "en"):
                assert (site / link.replace("{lang}", language)).is_file(), (page.name, link)


def test_pages_keep_their_security_policy(site: Path) -> None:
    for page in site.glob("*.html"):
        html = page.read_text(encoding="utf-8")
        policy = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', html)
        assert policy and "default-src" in policy[1] and "frame-ancestors" not in policy[1]


def test_documentation_is_translated_and_read_only(site: Path) -> None:
    for language, summary in (("es", "Listar artículos"), ("en", "List items")):
        schema = json.loads((site / f"openapi-{language}.json").read_text(encoding="utf-8"))
        assert schema["paths"]["/api/v1/items"]["get"]["summary"] == summary
        assert "Authorize" not in schema["info"]["description"]
        assert "CRUD" in schema["info"]["description"]
        assert '"supportedSubmitMethods": []' in (site / f"docs-{language}.html").read_text(encoding="utf-8")
