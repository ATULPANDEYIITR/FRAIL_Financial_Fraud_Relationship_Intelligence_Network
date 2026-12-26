"""Per-process API rate limiting for the single-instance FRAIL deployment."""
from __future__ import annotations

import json
import math
import threading
import time

from starlette.types import ASGIApp, Message, Receive, Scope, Send


class RateLimitMiddleware:
    """Apply a bounded fixed-window limit per ASGI client address to API routes.

    This is an abuse-control layer for a single-process deployment, not a distributed
    quota service. Health/readiness remain reachable for orchestration probes.
    """

    EXEMPT_PATHS = frozenset({"/api/health", "/api/ready"})
    MAX_TRACKED_CLIENTS = 10_000
    OVERFLOW_KEY = "__frail_rate_limit_overflow__"

    def __init__(
        self,
        app: ASGIApp,
        *,
        max_requests: int = 120,
        window_seconds: int = 60,
    ) -> None:
        if not 1 <= max_requests <= 100_000:
            raise ValueError("max_requests must be between 1 and 100000")
        if not 1 <= window_seconds <= 3600:
            raise ValueError("window_seconds must be between 1 and 3600")
        self.app = app
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._lock = threading.Lock()
        self._clients: dict[str, tuple[int, int]] = {}

    @staticmethod
    def _client_key(scope: Scope) -> str:
        client = scope.get("client")
        if not client or not client[0]:
            return "unknown"
        return str(client[0])[:128]

    def _consume(self, client_key: str, now: float) -> tuple[bool, int, int]:
        window_id = int(now // self.window_seconds)
        reset_after = max(1, math.ceil((window_id + 1) * self.window_seconds - now))

        with self._lock:
            current = self._clients.get(client_key)
            if current is None and len(self._clients) >= self.MAX_TRACKED_CLIENTS:
                self._clients = {
                    key: value
                    for key, value in self._clients.items()
                    if value[0] == window_id
                }
                if client_key not in self._clients and len(self._clients) >= self.MAX_TRACKED_CLIENTS:
                    client_key = self.OVERFLOW_KEY
                current = self._clients.get(client_key)

            count = current[1] if current and current[0] == window_id else 0
            count += 1
            self._clients[client_key] = (window_id, count)
            remaining = max(0, self.max_requests - count)
            return count <= self.max_requests, remaining, reset_after

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = str(scope.get("path", ""))
        if not path.startswith("/api/") or path in self.EXEMPT_PATHS:
            await self.app(scope, receive, send)
            return

        allowed, remaining, reset_after = self._consume(
            self._client_key(scope), time.monotonic()
        )
        rate_headers = [
            (b"x-ratelimit-limit", str(self.max_requests).encode("ascii")),
            (b"x-ratelimit-remaining", str(remaining).encode("ascii")),
            (b"x-ratelimit-reset", str(reset_after).encode("ascii")),
        ]
        if not allowed:
            body = json.dumps(
                {
                    "detail": "API request rate limit exceeded.",
                    "retry_after_seconds": reset_after,
                },
                separators=(",", ":"),
            ).encode("utf-8")
            headers = [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode("ascii")),
                (b"retry-after", str(reset_after).encode("ascii")),
                *rate_headers,
            ]
            await send({"type": "http.response.start", "status": 429, "headers": headers})
            await send({"type": "http.response.body", "body": body})
            return

        async def send_with_rate_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                present = {name.lower() for name, _ in headers}
                headers.extend((name, value) for name, value in rate_headers if name not in present)
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_rate_headers)
