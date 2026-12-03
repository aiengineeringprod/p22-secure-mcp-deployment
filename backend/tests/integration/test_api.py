"""REST contract tests: operations, metadata, tenant-scoped reads, fixture helpers and the request-path trace."""

import pytest

from app.config import SERVER_VERSION
from tests.conftest import reset_database
from tests.support import make_settings

pytestmark = pytest.mark.db


async def test_liveness_and_readiness(client):
    assert (await client.get("/health/live")).json()["status"] == "alive"
    ready = await client.get("/health/ready")
    assert ready.status_code == 200 and ready.json() == {"status": "ready"}


async def test_protected_resource_metadata_names_the_audience_and_issuer(client, app):
    body = (await client.get("/.well-known/oauth-protected-resource")).json()
    assert body["resource"] == "p22-ticket-mcp"
    assert body["authorization_servers"] == [app.state.settings.jwt_issuer]
    assert "tickets.write" in body["scopes_supported"]


async def test_capabilities_list_every_tool_with_its_scope(client, mint):
    response = await client.get("/api/v1/capabilities", headers={"Authorization": f"Bearer {mint('reader_valid')}"})
    assert response.status_code == 200
    tools = {tool["name"]: tool for tool in response.json()["tools"]}
    assert tools["search_tickets"]["required_scope"] == "tickets.read"
    assert tools["close_ticket"]["required_scope"] == "tickets.write"
    assert tools["close_ticket"]["side_effect"] is True
    assert response.json()["server_version"] == SERVER_VERSION


async def test_session_reports_the_verified_claims(client, mint):
    response = await client.get("/api/v1/session", headers={"Authorization": f"Bearer {mint('writer_valid', 'svc-7')}"})
    body = response.json()
    assert body["subject"] == "svc-7"
    assert body["tenant_id"] == "acme-support"
    assert body["scopes"] == ["tickets.read", "tickets.write"]


async def test_ticket_list_is_tenant_scoped(client, mint):
    acme = (
        await client.get("/api/v1/tickets?limit=50", headers={"Authorization": f"Bearer {mint('reader_valid')}"})
    ).json()
    other = (
        await client.get("/api/v1/tickets?limit=50", headers={"Authorization": f"Bearer {mint('other_tenant_writer')}"})
    ).json()
    assert {t["ticket_id"] for t in other} == {"TKT-3001"}
    assert "TKT-3001" not in {t["ticket_id"] for t in acme}
    assert all(t["ticket_id"].startswith("TKT-") for t in acme)


async def test_ticket_list_limit_boundaries(client, mint):
    headers = {"Authorization": f"Bearer {mint('reader_valid')}"}
    assert (await client.get("/api/v1/tickets?limit=0", headers=headers)).status_code == 422
    assert (await client.get("/api/v1/tickets?limit=51", headers=headers)).status_code == 422
    assert len((await client.get("/api/v1/tickets?limit=1", headers=headers)).json()) == 1


async def test_audit_needs_ops_read_and_is_hash_only(client, mint):
    await client.get("/api/v1/tickets", headers={"Authorization": f"Bearer {mint('reader_valid')}"})
    denied = await client.get("/api/v1/audit", headers={"Authorization": f"Bearer {mint('reader_valid')}"})
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "INSUFFICIENT_SCOPE"
    events = (await client.get("/api/v1/audit", headers={"Authorization": f"Bearer {mint('ops_valid')}"})).json()
    assert events, "expected audit rows for the earlier denied request"
    assert all(len(e["subject_hash"]) == 16 for e in events)
    assert all("eyJ" not in str(e) for e in events)


async def test_controls_inventory_names_real_files(client):
    controls = (await client.get("/api/v1/controls")).json()
    files = {c["file"] for c in controls}
    for required in (
        "app/security/tls.py",
        "app/security/origin.py",
        "app/security/jwt_validator.py",
        "app/security/scopes.py",
        "app/security/rate_limit.py",
        "app/security/passthrough.py",
    ):
        assert required in files


async def test_taxonomy_has_every_category_the_spec_needs(client):
    categories = {entry["category"] for entry in (await client.get("/api/v1/taxonomy")).json()}
    assert {
        "authentication",
        "authorization",
        "conflict",
        "rate_limit",
        "dependency_timeout",
        "unknown_remote_outcome",
        "internal",
        "validation",
        "not_found",
    } <= categories


async def test_code_endpoint_is_allowlisted(client):
    ok = await client.get("/api/v1/code/jwt_validator")
    assert ok.status_code == 200 and "def verify" in ok.json()["source"]
    missing = await client.get("/api/v1/code/config")
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "MODULE_NOT_FOUND"


async def test_every_operation_has_a_summary_and_tag(client):
    spec = (await client.get("/openapi.json")).json()
    operations = [(p, m, op) for p, methods in spec["paths"].items() for m, op in methods.items()]
    assert len(operations) >= 14
    for path, method, operation in operations:
        assert operation.get("summary"), f"{method} {path} lacks a summary"
        assert operation.get("tags"), f"{method} {path} lacks a tag"


async def test_trace_shows_allow_for_writer_closing_a_ticket(client):
    body = (
        await client.post("/api/v1/gate/trace", json={"token_scenario": "writer_valid", "tool": "close_ticket"})
    ).json()
    assert body["outcome"] == "allow" and body["denied_at"] is None
    assert [s["decision"] for s in body["stages"]] == ["allow"] * 6


async def test_trace_shows_scope_denial_for_reader_closing_a_ticket(client):
    body = (
        await client.post("/api/v1/gate/trace", json={"token_scenario": "reader_valid", "tool": "close_ticket"})
    ).json()
    assert body["outcome"] == "deny" and body["denied_at"] == "scope"
    stages = {s["name"]: s for s in body["stages"]}
    assert stages["scope"]["code"] == "INSUFFICIENT_SCOPE"
    assert stages["tool"]["decision"] == "skipped"


async def test_trace_refuses_a_rebinding_host(client):
    body = (await client.post("/api/v1/gate/trace", json={"host": "evil.example", "tool": "search_tickets"})).json()
    assert body["denied_at"] == "origin"
    assert body["stages"][1]["code"] == "HOST_NOT_ALLOWED"


async def test_fixture_routes_are_hidden_when_the_fixture_issuer_is_off(db_url):
    from app.main import create_app

    await reset_database(db_url)
    application = create_app(make_settings(db_url, fixture_issuer=False))
    import httpx

    async with application.router.lifespan_context(application):
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
            assert (await http.post("/api/v1/fixtures/tokens", json={"scenario": "reader_valid"})).status_code == 404
            assert (await http.post("/api/v1/gate/trace", json={})).status_code == 404
            # With no keys configured, a token from any fixture scenario is refused at the token stage.
            refused = await http.get("/api/v1/session", headers={"Authorization": "Bearer eyJhbGciOiJSUzI1NiJ9.e30.x"})
            assert refused.status_code == 401
