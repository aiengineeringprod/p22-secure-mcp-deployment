"""Shared test helpers. Test keys and tokens are minted per run by the local test issuer; none is a secret."""

import httpx

from app.config import Settings

MCP_HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json, text/event-stream",
    "MCP-Protocol-Version": "2025-06-18",
}
TEST_ORIGIN = "http://127.0.0.1:5222"


def make_settings(db_url: str, **overrides) -> Settings:
    base = {
        "database_url": db_url,
        "allowed_hosts": ("test", "localhost", "127.0.0.1", "testserver", "127.0.0.1:5222"),
        "allowed_origins": (TEST_ORIGIN,),
        "rate_limit_per_minute": 10_000,
        "downstream_deadline_ms": 500,
        "downstream_read_retries": 2,
        "downstream_slow_seconds": 1.0,
    }
    base.update(overrides)
    return Settings(**base)


async def rpc(
    client: httpx.AsyncClient,
    token: str | None,
    method: str,
    params: dict | None = None,
    request_id: int = 1,
    headers: dict | None = None,
) -> httpx.Response:
    all_headers = dict(MCP_HEADERS)
    if token is not None:
        all_headers["Authorization"] = f"Bearer {token}"
    all_headers.update(headers or {})
    body: dict = {"jsonrpc": "2.0", "id": request_id, "method": method}
    if params is not None:
        body["params"] = params
    return await client.post("/mcp", json=body, headers=all_headers)


async def call_tool(client: httpx.AsyncClient, token: str, name: str, arguments: dict) -> dict:
    response = await rpc(client, token, "tools/call", {"name": name, "arguments": arguments})
    assert response.status_code == 200, response.text
    return response.json()["result"]
