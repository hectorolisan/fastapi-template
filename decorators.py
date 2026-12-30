import io
import sys
from collections.abc import Callable
from functools import wraps
from typing import ParamSpec, TypeVar

from rich.console import Console
from rich.markup import escape

P = ParamSpec("P")
R = TypeVar("R")
console = Console()

# redirected output on Windows defaults to cp1252, which cannot encode ✓ or ❌
if isinstance(sys.stdout, io.TextIOWrapper):
    sys.stdout.reconfigure(encoding="utf-8")


def print_styled(message: str, error_type: str | None = None, color: str = "white") -> None:
    """Imprime un mensaje con estilo usando rich."""
    console.print(f"[{color}]{f'❌ ({error_type}) ' if error_type else ''}{escape(message)}[/{color}]")


def handle_errors(error_message: str) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Decorador para manejar excepciones y mostrar errores con estilo."""

    def decorator(func: Callable[P, R]) -> Callable[P, R]:
        @wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            try:
                return func(*args, **kwargs)
            except Exception as e:
                print_styled(message=f"{error_message}: {e}\n", error_type=type(e).__name__, color="red")
                sys.exit(1)

        return wrapper

    return decorator
