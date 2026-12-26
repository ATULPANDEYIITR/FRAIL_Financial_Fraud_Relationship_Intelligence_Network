"""ASGI request-size enforcement and consistent browser security headers."""
from __future__ import annotations

import json

from starlette.types import ASGIApp, Message, Receive, Scope, Send

MAX_REQUEST_BODY_BYTES = 2_000_000


class _RequestBodyTooLarge(Exception):
    """Raised when streamed request bytes exceed the configured limit."""


class RequestSecurityMiddleware:
    """Enforce a hard request-body limit and attach security headers to every response.

    The limit is checked against Content-Length when present and against the actual
    bytes delivered by ASGI receive, so chunked or lengthless requests are bounded too.
    """

    def __init__(self, app: ASGIApp, max_body_bytes: int = MAX_REQUEST_BODY_BYTES) -> None:
        if max_body_bytes < 1:
            raise ValueError("max_body_bytes must be a positive integer")
        self.app = app
        self.max_body_bytes = max_body_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_started = False

        async def send_with_security_headers(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
                headers = list(message.get("headers", []))
                present = {name.lower() for name, _ in headers}
                additions = [
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"referrer-policy", b"strict-origin-when-cross-origin"),
                    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
                    (
                        b"content-security-policy",
                        b"default-src 'self'; script-src 'self'; style-src 'self'; "
                        b"img-src 'self' data:; connect-src 'self'; object-src 'none'; "
                        b"base-uri 'self'; frame-ancestors 'none'",
                    ),
                    (
                        b"cache-control",
                        b"no-store" if scope.get("path", "").startswith("/api/") else b"no-cache",
                    ),
                ]
                if scope.get("scheme") == "https":
                    additions.append(
                        (b"strict-transport-security", b"max-age=31536000; includeSubDomains")
                    )
                headers.extend((name, value) for name, value in additions if name not in present)
                message = {**message, "headers": headers}
            await send(message)

        async def reject(status_code: int, detail: str) -> None:
            body = json.dumps({"detail": detail}, separators=(",", ":")).encode("utf-8")
            await send_with_security_headers(
                {
                    "type": "http.response.start",
                    "status": status_code,
                    "headers": [
                        (b"content-type", b"application/json"),
                        (b"content-length", str(len(body)).encode("ascii")),
                    ],
                }
            )
            await send_with_security_headers({"type": "http.response.body", "body": body})

        headers = scope.get("headers", [])
        content_lengths = [value for name, value in headers if name.lower() == b"content-length"]
        transfer_encodings = [
            value for name, value in headers if name.lower() == b"transfer-encoding"
        ]

        if len(content_lengths) > 1 or (content_lengths and transfer_encodings):
            await reject(400, "Invalid request framing headers.")
            return

        if content_lengths:
            try:
                declared_length = content_lengths[0].strip()
                if not declared_length or not declared_length.isdigit():
                    raise ValueError
                declared_size = int(declared_length)
            except (ValueError, OverflowError):
                await reject(400, "Invalid Content-Length header.")
                return
            if declared_size > self.max_body_bytes:
                await reject(413, "Request body exceeds the configured size limit.")
                return

        received_bytes = 0

        async def limited_receive() -> Message:
            nonlocal received_bytes
            message = await receive()
            if message["type"] == "http.request":
                received_bytes += len(message.get("body", b""))
                if received_bytes > self.max_body_bytes:
                    raise _RequestBodyTooLarge
            return message

        try:
            await self.app(scope, limited_receive, send_with_security_headers)
        except _RequestBodyTooLarge:
            if not response_started:
                await reject(413, "Request body exceeds the configured size limit.")
