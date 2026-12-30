import math
import time
from collections import Counter
from ipaddress import IPv6Address, ip_address, ip_network

from fastapi import HTTPException, Request, status


def _client_key(request: Request) -> str:
    host = request.client.host if request.client else ""
    try:
        address = ip_address(host)
        if isinstance(address, IPv6Address) and address.ipv4_mapped is None:
            # one client usually owns a whole /64: counting single addresses would be easy to evade
            return str(ip_network((address, 64), strict=False))
    except ValueError:
        pass
    return host


class RateLimiter:
    """Dependencia que limita las peticiones de cada IP en una ventana de tiempo fija."""

    # shortcut: counts live in memory, one set per process. Use Redis when running several workers.

    def __init__(self, limit: int, seconds: int) -> None:
        """Configura el límite.

        Args:
            limit: Peticiones permitidas por IP en cada ventana.
            seconds: Duración de la ventana.
        """
        self._limit = limit
        self._seconds = seconds
        self.reset()

    def reset(self) -> None:
        """Empieza una ventana nueva, sin peticiones contadas."""
        self._hits: Counter[str] = Counter()
        self._ends_at = time.monotonic() + self._seconds

    async def __call__(self, request: Request) -> None:
        """Cuenta la petición.

        Raises:
            HTTPException: 429 si la IP supera el límite, con la espera en `Retry-After`.
        """
        if time.monotonic() >= self._ends_at:
            self.reset()
        key = _client_key(request)
        self._hits[key] += 1
        if self._hits[key] > self._limit:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "Demasiadas peticiones. Inténtalo más tarde",
                headers={"Retry-After": str(max(1, math.ceil(self._ends_at - time.monotonic())))},
            )


login_limiter = RateLimiter(limit=10, seconds=60)
register_limiter = RateLimiter(limit=10, seconds=3600)
