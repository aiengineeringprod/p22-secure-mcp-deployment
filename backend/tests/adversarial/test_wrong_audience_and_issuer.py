"""Adversarial: a token minted for another resource, or by another issuer, is refused even if correctly signed."""

import time

import jwt
import pytest

from tests.support import rpc

pytestmark = pytest.mark.db


@pytest.mark.parametrize(
    ("scenario", "reason"),
    [("wrong_audience", "wrong audience"), ("wrong_issuer", "wrong issuer")],
)
async def test_token_for_another_audience_or_issuer_is_refused(client, mint, scenario, reason):
    response = await rpc(client, mint(scenario), "tools/list")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_TOKEN"
    assert reason in response.json()["error"]["message"]


async def test_wrong_audience_is_refused_on_rest_too(client, mint):
    response = await client.get("/api/v1/session", headers={"Authorization": f"Bearer {mint('wrong_audience')}"})
    assert response.status_code == 401


async def test_audience_list_containing_this_resource_is_accepted(client, app):
    issuer = app.state.issuer
    now = int(time.time())
    token = jwt.encode(
        {
            "sub": "svc-multi-aud",
            "iss": issuer.issuer,
            "aud": ["another-api", "p22-ticket-mcp"],
            "exp": now + 600,
            "iat": now,
            "tenant_id": "acme-support",
            "scope": "tickets.read",
        },
        key=issuer._private,
        algorithm="RS256",
        headers={"kid": "p22-local-test-1"},
    )
    response = await rpc(client, token, "tools/list")
    assert response.status_code == 200


async def test_audience_list_without_this_resource_is_refused(client, app):
    issuer = app.state.issuer
    now = int(time.time())
    token = jwt.encode(
        {
            "sub": "svc-multi-aud",
            "iss": issuer.issuer,
            "aud": ["another-api"],
            "exp": now + 600,
            "iat": now,
            "tenant_id": "acme-support",
            "scope": "tickets.read",
        },
        key=issuer._private,
        algorithm="RS256",
        headers={"kid": "p22-local-test-1"},
    )
    response = await rpc(client, token, "tools/list")
    assert response.status_code == 401
