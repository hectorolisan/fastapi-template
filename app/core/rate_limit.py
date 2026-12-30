import math
import time
from collections import Counter
from ipaddress import IPv6Address, ip_address, ip_network

from fastapi import HTTPException, Request, status


def client_key(request: Request) -> str:
    """Identify the client by its IP, or by its /64 network in IPv6."""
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
    """Limit how many times a key appears in a fixed time window.

    As a FastAPI dependency, it limits the requests of each IP.
    """

    # shortcut: counts live in memory, one set per process. Use Redis when running several workers.

    def __init__(self, limit: int, seconds: int) -> None:
        """Set the limit.

        Args:
            limit: Times allowed per key in each window.
            seconds: Length of the window.
        """
        self._limit = limit
        self._seconds = seconds
        self.reset()

    def reset(self) -> None:
        """Start a new window, with nothing counted."""
        self._hits: Counter[str] = Counter()
        self._ends_at = time.monotonic() + self._seconds

    def hit(self, key: str) -> None:
        """Count one appearance of the key.

        Raises:
            HTTPException: 429 if the key exceeds the limit, with the wait in `Retry-After`.
        """
        if time.monotonic() >= self._ends_at:
            self.reset()
        self._hits[key] += 1
        if self._hits[key] > self._limit:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "Demasiadas peticiones. Inténtalo más tarde",
                headers={"Retry-After": str(max(1, math.ceil(self._ends_at - time.monotonic())))},
            )

    def forgive(self, key: str) -> None:
        """Take back one appearance of the key."""
        self._hits[key] -= 1

    async def __call__(self, request: Request) -> None:
        """Count the request for the IP that sends it."""
        self.hit(client_key(request))


login_limiter = RateLimiter(limit=10, seconds=60)
register_limiter = RateLimiter(limit=10, seconds=3600)

# Failed logins. The first limit stops one IP long before the second one,
# so locking the account of someone else takes at least 10 IPs.
ip_account_limiter = RateLimiter(limit=10, seconds=3600)
account_limiter = RateLimiter(limit=100, seconds=3600)
