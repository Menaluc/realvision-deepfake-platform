"""Limits how many videos one client IP can upload in a time window.

Uploads are the expensive request (decoding plus 16 frames through the CNN,
on a shared CPU), so only POST /api/analyses is limited. Plain ASGI
middleware, like UploadLimitMiddleware, so a limited request is answered
before its body is read.

The counts live in memory, like the analysis cache: they reset on restart
and are per process, which matches the one-worker deployment.
"""

import math
import time
from collections import deque
from collections.abc import Callable

from starlette.types import ASGIApp, Receive, Scope, Send

from app.api.error_handlers import error_response
from app.api.upload_limit import UPLOAD_PATH
from app.errors import RateLimited


class RateLimiter:
    """Sliding window: at most `limit` hits per key in any `window_seconds`."""

    def __init__(
        self,
        limit: int,
        window_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.limit = limit
        self.window_seconds = window_seconds
        self.clock = clock
        self._hits: dict[str, deque[float]] = {}

    def hit(self, key: str) -> float | None:
        """Records a hit for key and returns None, or, when key is over the
        limit, records nothing and returns the seconds until it may retry."""
        now = self.clock()
        self._forget_before(now - self.window_seconds)

        hits = self._hits.setdefault(key, deque())
        if len(hits) >= self.limit:
            # The oldest hit in the window is the next one to leave it
            return hits[0] + self.window_seconds - now

        hits.append(now)
        return None

    def _forget_before(self, cutoff: float) -> None:
        # Sweeps every key, so clients that stopped uploading don't stay in
        # memory. Linear in the number of recent clients, and it only runs
        # on uploads, which are few.
        for key in list(self._hits):
            hits = self._hits[key]
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if not hits:
                del self._hits[key]


def client_ip(scope: Scope, trusted_proxy_hops: int) -> str:
    """The client's IP, read through `trusted_proxy_hops` reverse proxies.

    Each proxy appends the address it received the request from to
    X-Forwarded-For, so with N trusted proxies the client is the Nth entry
    from the right. Entries further left came from the client and can be
    forged, so they are never used when there are enough entries.
    """
    if trusted_proxy_hops > 0:
        # A header repeated several times is one comma-separated list
        values = [
            value.decode("latin-1")
            for name, value in scope["headers"]
            if name == b"x-forwarded-for"
        ]
        addresses = [
            address.strip()
            for address in ",".join(values).split(",")
            if address.strip()
        ]
        if len(addresses) >= trusted_proxy_hops:
            return addresses[-trusted_proxy_hops]
        if addresses:
            # Fewer proxies than configured: the leftmost entry is the best
            # guess left
            return addresses[0]

    client = scope.get("client")
    return client[0] if client else "unknown"


class UploadRateLimitMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        retry_after = self.check(scope)

        if retry_after is not None:
            error = RateLimited()
            response = error_response(
                error.status_code,
                error.code,
                error.message,
                headers={"Retry-After": str(max(1, math.ceil(retry_after)))},
            )
            await response(scope, receive, send)
            return

        await self.app(scope, receive, send)

    @staticmethod
    def check(scope: Scope) -> float | None:
        """None to let the request through, else the seconds to wait."""
        if scope["type"] != "http" or scope["method"] != "POST":
            return None

        if scope["path"] != UPLOAD_PATH:
            return None

        state = scope["app"].state

        # Degraded: let the route answer 503; uploads can't run anyway
        if state.predictor is None or state.rate_limiter is None:
            return None

        ip = client_ip(scope, state.settings.trusted_proxy_hops)
        return state.rate_limiter.hit(ip)
