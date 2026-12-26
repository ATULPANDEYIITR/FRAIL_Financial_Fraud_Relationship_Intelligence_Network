from __future__ import annotations

import asyncio

import pytest

from src.frail.ratelimit import RateLimitMiddleware


async def passthrough_app(scope, receive, send):
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": b"ok"})


def invoke(middleware, scope_path: str, client_host: str = "192.0.2.10"):
    messages = [{"type": "http.request", "body": b"", "more_body": False}]
    sent = []

    async def receive():
        if messages:
            return messages.pop(0)
        return {"type": "http.disconnect"}

    async def send(message):
        sent.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": scope_path,
        "raw_path": scope_path.encode("ascii"),
        "query_string": b"",
        "headers": [],
        "client": (client_host, 1234),
        "server": ("testserver", 80),
    }

    async def run():
        await middleware(scope, receive, send)

    asyncio.run(run())
    start = next(item for item in sent if item["type"] == "http.response.start")
    headers = dict(start.get("headers", []))
    body = b"".join(item.get("body", b"") for item in sent if item["type"] == "http.response.body")
    return start["status"], headers, body


def test_api_rate_limit_returns_429_and_retry_after():
    middleware = RateLimitMiddleware(passthrough_app, max_requests=2, window_seconds=60)
    assert invoke(middleware, "/api/transactions")[0] == 200
    assert invoke(middleware, "/api/summary")[0] == 200
    status_code, headers, body = invoke(middleware, "/api/analytics")

    assert status_code == 429
    assert headers[b"retry-after"].isdigit()
    assert headers[b"x-ratelimit-limit"] == b"2"
    assert headers[b"x-ratelimit-remaining"] == b"0"
    assert b"rate limit exceeded" in body


def test_rate_limits_are_isolated_by_client_address():
    middleware = RateLimitMiddleware(passthrough_app, max_requests=1, window_seconds=60)
    assert invoke(middleware, "/api/transactions", "192.0.2.10")[0] == 200
    assert invoke(middleware, "/api/transactions", "192.0.2.11")[0] == 200
    assert invoke(middleware, "/api/transactions", "192.0.2.10")[0] == 429


def test_health_and_readiness_probes_are_exempt_from_rate_limits():
    middleware = RateLimitMiddleware(passthrough_app, max_requests=1, window_seconds=60)
    for _ in range(3):
        assert invoke(middleware, "/api/health")[0] == 200
        assert invoke(middleware, "/api/ready")[0] == 200


def test_non_api_routes_are_not_rate_limited():
    middleware = RateLimitMiddleware(passthrough_app, max_requests=1, window_seconds=60)
    for _ in range(3):
        assert invoke(middleware, "/")[0] == 200


def test_invalid_rate_limit_configuration_is_rejected():
    with pytest.raises(ValueError, match="max_requests"):
        RateLimitMiddleware(passthrough_app, max_requests=0)
    with pytest.raises(ValueError, match="window_seconds"):
        RateLimitMiddleware(passthrough_app, window_seconds=0)
