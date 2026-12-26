from __future__ import annotations

import asyncio

from src.frail.middleware import RequestSecurityMiddleware


def dispatch(
    chunks: list[bytes],
    *,
    max_bytes: int = 5,
    headers=None,
    app_reads_body: bool = True,
):
    messages = [
        {"type": "http.request", "body": chunk, "more_body": index < len(chunks) - 1}
        for index, chunk in enumerate(chunks)
    ]
    if not messages:
        messages.append({"type": "http.request", "body": b"", "more_body": False})

    async def receive():
        if messages:
            return messages.pop(0)
        return {"type": "http.disconnect"}

    sent = []
    app_called = False

    async def send(message):
        sent.append(message)

    async def app(scope, app_receive, app_send):
        nonlocal app_called
        app_called = True
        received = bytearray()
        if app_reads_body:
            while True:
                message = await app_receive()
                if message["type"] != "http.request":
                    break
                received.extend(message.get("body", b""))
                if not message.get("more_body", False):
                    break
        await app_send({"type": "http.response.start", "status": 200, "headers": []})
        await app_send({"type": "http.response.body", "body": bytes(received)})

    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/api/test",
        "raw_path": b"/api/test",
        "query_string": b"",
        "headers": headers or [],
        "client": ("127.0.0.1", 1234),
        "server": ("testserver", 80),
    }

    async def run():
        middleware = RequestSecurityMiddleware(app, max_body_bytes=max_bytes)
        await middleware(scope, receive, send)

    asyncio.run(run())
    start = next(item for item in sent if item["type"] == "http.response.start")
    response_headers = dict(start.get("headers", []))
    body = b"".join(
        item.get("body", b"") for item in sent if item["type"] == "http.response.body"
    )
    return start, response_headers, body, app_called


def test_streamed_body_limit_rejects_lengthless_chunked_payload_and_sets_headers():
    start, headers, body, app_called = dispatch([b"1234", b"56"], max_bytes=5)

    assert start["status"] == 413
    assert b"configured size limit" in body
    assert app_called is False
    assert headers[b"x-content-type-options"] == b"nosniff"
    assert headers[b"x-frame-options"] == b"DENY"
    assert headers[b"cache-control"] == b"no-store"
    assert b"frame-ancestors 'none'" in headers[b"content-security-policy"]


def test_body_limit_is_enforced_even_when_endpoint_would_ignore_the_body():
    start, _, _, app_called = dispatch(
        [b"1234", b"56"], max_bytes=5, app_reads_body=False
    )

    assert start["status"] == 413
    assert app_called is False


def test_declared_oversized_body_is_rejected_before_application_reads_it():
    start, headers, _, app_called = dispatch(
        [b"small"],
        max_bytes=5,
        headers=[(b"content-length", b"6")],
    )

    assert start["status"] == 413
    assert app_called is False
    assert headers[b"x-content-type-options"] == b"nosniff"


def test_exact_limit_is_accepted_and_body_is_replayed_to_application():
    start, headers, body, app_called = dispatch([b"12", b"345"], max_bytes=5)

    assert start["status"] == 200
    assert body == b"12345"
    assert app_called is True
    assert headers[b"x-content-type-options"] == b"nosniff"
    assert headers[b"cache-control"] == b"no-store"


def test_invalid_content_length_and_conflicting_framing_are_rejected():
    invalid, _, _, invalid_called = dispatch(
        [b""], max_bytes=5, headers=[(b"content-length", b"five")]
    )
    conflicting, _, _, conflicting_called = dispatch(
        [b""],
        max_bytes=5,
        headers=[
            (b"content-length", b"0"),
            (b"transfer-encoding", b"chunked"),
        ],
    )

    assert invalid["status"] == 400
    assert conflicting["status"] == 400
    assert invalid_called is False
    assert conflicting_called is False


def test_content_length_must_match_received_body_bytes():
    start, _, body, app_called = dispatch(
        [b"123"],
        max_bytes=5,
        headers=[(b"content-length", b"5")],
    )

    assert start["status"] == 400
    assert b"does not match" in body
    assert app_called is False
