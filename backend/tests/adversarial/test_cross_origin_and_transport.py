"""Adversarial: DNS rebinding, cross-site browser requests and plaintext transport, over the real MCP route."""

import httpx
import pytest
import sqlalchemy

from app.main import create_app
from tests.conftest import reset_database
from tests.support import TEST_ORIGIN, make_settings, rpc

pytestmark = pytest.mark.db


async def test_cross_origin_browser_request_is_refused_even_with_a_valid_token(client, mint):
    response = await rpc(client, mint("writer_valid"), "tools/list", headers={"Origin": "https://evil.example"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ORIGIN_NOT_ALLOWED"


async def test_allowed_origin_with_valid_token_is_served(client, mint):
    response = await rpc(client, mint("reader_valid"), "tools/list", headers={"Origin": TEST_ORIGIN})
    assert response.status_code == 200


async def test_dns_rebinding_host_is_refused(client, mint):
    response = await rpc(client, mint("writer_valid"), "tools/list", headers={"Host": "rebind.example:5222"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "HOST_NOT_ALLOWED"


async def test_origin_check_runs_before_the_token_is_read(client):
    # A hostile browser with no token still gets the origin verdict, not a token verdict.
    response = await rpc(client, None, "tools/list", headers={"Origin": "https://evil.example"})
    assert response.json()["error"]["code"] == "ORIGIN_NOT_ALLOWED"


async def test_refused_cross_origin_requests_are_audited_without_a_tenant(client, app, mint):
    # Pre-authentication denials have no verified tenant, so they are stored untenanted: the tenant
    # audit API cannot show them to anyone, which keeps tenant isolation intact.
    await rpc(client, mint("reader_valid"), "tools/list", headers={"Origin": "https://evil.example"})
    async with app.state.services.store.engine.connect() as conn:
        rows = (
            await conn.execute(
                sqlalchemy.text(
                    "select stage, decision, code, tenant_id from audit_events where code = 'ORIGIN_NOT_ALLOWED'"
                )
            )
        ).all()
    assert rows and rows[0][0] == "origin" and rows[0][1] == "deny" and rows[0][3] is None


async def test_plaintext_is_refused_and_https_is_accepted_when_tls_is_required(db_url):
    await reset_database(db_url)
    application = create_app(make_settings(db_url, require_https=True, trust_forwarded_proto=True))
    async with application.router.lifespan_context(application):
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
            token = application.state.issuer.mint("reader_valid")
            plain = await rpc(http, token, "tools/list")
            assert plain.status_code == 403
            assert plain.json()["error"]["code"] == "TRANSPORT_INSECURE"
            secure = await rpc(http, token, "tools/list", headers={"X-Forwarded-Proto": "https"})
            assert secure.status_code == 200
            assert "max-age=" in secure.headers["Strict-Transport-Security"]


async def test_forwarded_proto_is_ignored_when_the_proxy_is_not_trusted(db_url):
    await reset_database(db_url)
    application = create_app(make_settings(db_url, require_https=True, trust_forwarded_proto=False))
    async with application.router.lifespan_context(application):
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
            token = application.state.issuer.mint("reader_valid")
            spoofed = await rpc(http, token, "tools/list", headers={"X-Forwarded-Proto": "https"})
            assert spoofed.status_code == 403
