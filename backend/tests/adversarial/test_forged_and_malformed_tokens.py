"""Adversarial: forged, unsigned, expired and malformed tokens are refused at the token stage over HTTP."""

import pytest

from tests.support import rpc

pytestmark = pytest.mark.db


@pytest.mark.parametrize("scenario", ["forged_signature", "alg_none", "expired", "no_tenant_claim"])
async def test_forged_expired_or_unsigned_tokens_get_401_with_a_challenge(client, mint, scenario):
    response = await rpc(client, mint(scenario), "tools/list")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_TOKEN"
    challenge = response.headers["WWW-Authenticate"]
    assert challenge.startswith("Bearer ")
    assert "resource_metadata=" in challenge and 'error="invalid_token"' in challenge


async def test_token_forged_into_a_writer_still_cannot_close_without_a_valid_signature(client, mint):
    response = await rpc(
        client,
        mint("forged_signature"),
        "tools/call",
        {"name": "close_ticket", "arguments": {"ticket_id": "TKT-1001", "idempotency_key": "forged-key-01"}},
    )
    assert response.status_code == 401
    still_open = await rpc(
        client, mint("writer_valid"), "tools/call", {"name": "get_ticket", "arguments": {"ticket_id": "TKT-1001"}}
    )
    assert still_open.json()["result"]["structuredContent"]["status"] == "open"


async def test_missing_header_is_unauthenticated_with_a_challenge(client):
    response = await rpc(client, None, "tools/list")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"
    assert 'resource_metadata="' in response.headers["WWW-Authenticate"]


@pytest.mark.parametrize("header", ["Basic dXNlcjpwYXNz", "Bearer", "Bearer a b c", "bearer"])
async def test_non_bearer_authorization_headers_are_refused(client, header):
    response = await rpc(client, None, "tools/list", headers={"Authorization": header})
    assert response.status_code == 401


async def test_token_in_the_query_string_is_never_read(client, mint):
    token = mint("writer_valid")
    response = await client.post(
        f"/mcp?access_token={token}",
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream"},
    )
    assert response.status_code == 401


async def test_valid_token_is_still_required_on_rest_routes(client):
    assert (await client.get("/api/v1/session")).status_code == 401
    assert (await client.get("/api/v1/tickets")).status_code == 401
