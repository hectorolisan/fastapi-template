import json
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import Depends, Request

Language = Literal["es", "en"]

# Spanish text -> English text. The welcome page reads the same file.
ENGLISH: dict[str, str] = json.loads(
    (Path(__file__).parents[1] / "static" / "locales" / "en.json").read_text(encoding="utf-8")
)


def _quality(parameters: str) -> float:
    try:
        return float(parameters.strip().removeprefix("q=")) if parameters else 1.0
    except ValueError:
        return 0.0


def get_language(request: Request) -> Language:
    """Choose the language from `?lang=` or the `Accept-Language` header. Spanish by default."""
    options = [(1.0, request.query_params.get("lang", ""))]
    # shortcut: 10 languages are enough, the header comes from the client and may be huge
    for entry in request.headers.get("Accept-Language", "").split(",", 10)[:10]:
        tag, _, parameters = entry.partition(";")
        options.append((_quality(parameters), tag.strip()))
    # sorted() keeps the order of equal values, so ?lang= goes first
    for quality, tag in sorted(options, key=lambda option: -option[0]):
        code = tag.partition("-")[0].lower()
        if quality > 0 and code == "en":
            return "en"
        if quality > 0 and code == "es":
            return "es"
    return "es"


LanguageDep = Annotated[Language, Depends(get_language)]


def translate(text: str, language: Language) -> str:
    """Translate a Spanish text. Without a translation, return it unchanged."""
    return ENGLISH.get(text, text) if language == "en" else text


def translate_schema(node: Any, language: Language) -> Any:
    """Copy an OpenAPI schema with its summaries and descriptions translated."""
    if isinstance(node, list):
        return [translate_schema(value, language) for value in node]
    if isinstance(node, dict):
        return {
            key: translate(value, language)
            if key in ("summary", "description") and isinstance(value, str)
            else translate_schema(value, language)
            for key, value in node.items()
        }
    return node
