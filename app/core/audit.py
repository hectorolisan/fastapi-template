import json
import logging

from fastapi import Request

logger = logging.getLogger("app.security")


def log_event(request: Request, event: str, user: str | None = None) -> None:
    """Log a security event, without passwords or tokens.

    Args:
        request: Request that causes it.
        event: Name of the event.
        user: User involved. By default, the one that authenticated the request.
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
