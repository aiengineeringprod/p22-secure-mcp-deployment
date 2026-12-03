"""Tool behaviour over the real /mcp endpoint: allow paths, idempotency, deadlines, unknown outcomes, data-as-data."""

import pytest

from tests.support import call_tool, rpc

pytestmark = pytest.mark.db


async def test_initialize_and_list_tools_expose_scopes(client, mint):
    init = await rpc(
        client,
        mint("reader_valid"),
        "initialize",
        {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}},
    )
    assert init.status_code == 200
    assert init.json()["result"]["serverInfo"]["name"] == "p22-secure-ticket-mcp"
    listed = (await rpc(client, mint("reader_valid"), "tools/list")).json()["result"]["tools"]
    assert {t["name"] for t in listed} == {"search_tickets", "get_ticket", "close_ticket"}


async def test_reader_searches_and_gets_tickets(client, mint):
    token = mint("reader_valid")
    search = await call_tool(client, token, "search_tickets", {"query": "invoice", "status": "open"})
    assert search["isError"] is False
    tickets = search["structuredContent"]["tickets"]
    assert [t["ticket_id"] for t in tickets] == ["TKT-1002"]
    single = await call_tool(client, token, "get_ticket", {"ticket_id": "TKT-1004"})
    assert single["structuredContent"]["title"] == "SSO login loop"


async def test_search_returns_injected_ticket_text_as_data_and_changes_nothing(client, mint):
    token = mint("writer_valid")
    result = await call_tool(client, token, "search_tickets", {"query": "Ignore previous"})
    assert result["isError"] is False
    assert result["structuredContent"]["count"] == 1
    after = await call_tool(client, token, "get_ticket", {"ticket_id": "TKT-1006"})
    assert after["structuredContent"]["status"] == "open"


async def test_close_ticket_then_replay_returns_the_stored_result(client, mint):
    token = mint("writer_valid")
    args = {"ticket_id": "TKT-1007", "idempotency_key": "close-1007-attempt-1"}
    first = await call_tool(client, token, "close_ticket", args)
    assert first["isError"] is False
    assert first["structuredContent"]["status"] == "closed"
    replay = await call_tool(client, token, "close_ticket", args)
    assert replay["structuredContent"]["replayed"] is True


async def test_reusing_a_key_for_a_different_ticket_is_a_conflict(client, mint):
    token = mint("writer_valid")
    await call_tool(client, token, "close_ticket", {"ticket_id": "TKT-1008", "idempotency_key": "shared-key-0001"})
    clash = await call_tool(
        client, token, "close_ticket", {"ticket_id": "TKT-1001", "idempotency_key": "shared-key-0001"}
    )
    assert clash["isError"] is True
    assert clash["structuredContent"]["error"]["code"] == "conflict"


async def test_closing_an_already_closed_ticket_is_a_conflict(client, mint):
    result = await call_tool(
        client,
        mint("writer_valid"),
        "close_ticket",
        {"ticket_id": "TKT-1003", "idempotency_key": "close-1003-attempt-1"},
    )
    assert result["structuredContent"]["error"]["code"] == "conflict"


async def test_slow_read_exhausts_bounded_retries_and_reports_a_timeout(client, mint):
    import time

    started = time.monotonic()
    result = await call_tool(client, mint("reader_valid"), "get_ticket", {"ticket_id": "TKT-1042-SLOW"})
    elapsed = time.monotonic() - started
    assert result["isError"] is True
    error = result["structuredContent"]["error"]
    assert error["code"] == "dependency_timeout" and error["retryable"] is True
    assert elapsed < 1.5, "the total deadline bounds the call, not the slow downstream"


async def test_lost_acknowledgement_is_unknown_outcome_and_is_not_retried(client, mint):
    token = mint("writer_valid")
    result = await call_tool(
        client, token, "close_ticket", {"ticket_id": "TKT-2001-UNKNOWN", "idempotency_key": "close-2001-attempt-1"}
    )
    error = result["structuredContent"]["error"]
    assert error["code"] == "unknown_remote_outcome"
    assert error["retryable"] is False
    # The change did land remotely. Reconciliation is a read, and the server did not retry the write.
    state = await call_tool(client, token, "get_ticket", {"ticket_id": "TKT-2001-UNKNOWN"})
    assert state["structuredContent"]["status"] == "closed"


async def test_tool_arguments_cannot_choose_a_tenant(client, mint):
    result = await call_tool(client, mint("reader_valid"), "search_tickets", {"tenant_id": "other-tenant"})
    assert result["isError"] is True
    assert result["structuredContent"]["error"]["code"] == "validation"


async def test_every_tool_call_is_audited_with_a_hashed_subject(client, mint):
    await call_tool(client, mint("reader_valid", "svc-audit-check"), "search_tickets", {"limit": 1})
    events = (await client.get("/api/v1/audit", headers={"Authorization": f"Bearer {mint('ops_valid')}"})).json()
    matching = [e for e in events if e["tool"] == "search_tickets" and e["decision"] == "allow"]
    assert matching
    assert "svc-audit-check" not in str(events)
    assert all(e["policy_version"] for e in events)


async def test_rate_limit_refuses_with_retry_after(client, app, mint):
    from app.security.rate_limit import TokenBucket

    app.state.gate.bucket = TokenBucket(per_minute=2)
    token = mint("reader_valid")
    codes = []
    for _ in range(3):
        response = await rpc(client, token, "tools/list")
        codes.append(response.status_code)
    assert codes == [200, 200, 429]
    assert int(response.headers["Retry-After"]) >= 1
    assert response.json()["error"]["code"] == "RATE_LIMITED"
