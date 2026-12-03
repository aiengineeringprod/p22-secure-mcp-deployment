"""Adversarial and boundary: a valid token without the scope a tool needs is denied and the denial is audited."""

import pytest

from tests.support import call_tool, rpc

pytestmark = pytest.mark.db


async def test_reader_cannot_close_a_ticket_and_the_ticket_stays_open(client, mint):
    token = mint("reader_valid")
    result = await call_tool(
        client, token, "close_ticket", {"ticket_id": "TKT-1002", "idempotency_key": "reader-try-001"}
    )
    assert result["isError"] is True
    assert result["structuredContent"]["error"]["code"] == "authorization"
    still = await call_tool(client, mint("writer_valid"), "get_ticket", {"ticket_id": "TKT-1002"})
    assert still["structuredContent"]["status"] == "open"


async def test_scope_denial_is_audited_as_a_scope_stage_deny(client, mint):
    await call_tool(
        client, mint("reader_valid"), "close_ticket", {"ticket_id": "TKT-1002", "idempotency_key": "reader-try-002"}
    )
    events = (
        await client.get("/api/v1/audit?limit=20", headers={"Authorization": f"Bearer {mint('ops_valid')}"})
    ).json()
    denials = [e for e in events if e["tool"] == "close_ticket" and e["decision"] == "deny"]
    assert denials and denials[0]["stage"] == "scope" and denials[0]["code"] == "INSUFFICIENT_SCOPE"


async def test_unknown_tool_is_refused_even_for_a_writer(client, mint):
    result = await call_tool(client, mint("writer_valid"), "drop_all_tickets", {})
    assert result["isError"] is True
    assert result["structuredContent"]["error"]["code"] == "not_found"


async def test_ops_scope_does_not_grant_ticket_access(client, mint):
    result = await call_tool(client, mint("ops_valid"), "search_tickets", {})
    assert result["structuredContent"]["error"]["code"] == "authorization"


async def test_metrics_need_ops_read(client, mint):
    assert (
        await client.get("/metrics", headers={"Authorization": f"Bearer {mint('reader_valid')}"})
    ).status_code == 403
    metrics = await client.get("/metrics", headers={"Authorization": f"Bearer {mint('ops_valid')}"})
    assert metrics.status_code == 200 and "p22_gate_decisions" in metrics.text


@pytest.mark.parametrize("scenario", ["reader_valid", "writer_valid"])
async def test_no_scope_no_tool_listing_change(client, mint, scenario):
    # tools/list is open to any valid token; visibility is not authorisation, and calls are still checked.
    response = await rpc(client, mint(scenario), "tools/list")
    assert response.status_code == 200
