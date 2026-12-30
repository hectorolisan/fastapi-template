import json
import logging

from fastapi import Request

logger = logging.getLogger("app.security")


def log_event(request: Request, event: str, user: str | None = None) -> None:
    """Registra un evento de seguridad, sin contraseñas ni tokens.

    Args:
        request: Petición que lo causa.
        event: Nombre del evento.
        user: Usuario implicado. Si falta, el que haya autenticado la petición.
    """
    entry = {
        "event": event,
        "user": user or getattr(request.state, "user", None),
        "ip": request.client.host if request.client else None,
        "method": request.method,
        "path": request.url.path,
    }
    # JSON escapes line breaks, so a crafted username cannot forge entries
    logger.info(json.dumps(entry))
