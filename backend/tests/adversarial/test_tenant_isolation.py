"""Adversarial: tenant isolation at the tool layer. A ticket in another tenant looks exactly like a missing ticket."""

import pytest

from tests.support import call_tool

pytestmark = pytest.mark.db


async def test_other_tenant_cannot_read_an_acme_ticket(client, mint):
    result = await call_tool(client, mint("other_tenant_writer"), "get_ticket", {"ticket_id": "TKT-1001"})
    assert result["isError"] is True
    assert result["structuredContent"]["error"]["code"] == "not_found"


async def test_acme_cannot_read_an_other_tenant_ticket(client, mint):
    result = await call_tool(client, mint("reader_valid"), "get_ticket", {"ticket_id": "TKT-3001"})
    assert result["structuredContent"]["error"]["code"] == "not_found"


async def test_cross_tenant_and_missing_tickets_return_identical_errors(client, mint):
    foreign = await call_tool(client, mint("reader_valid"), "get_ticket", {"ticket_id": "TKT-3001"})
    missing = await call_tool(client, mint("reader_valid"), "get_ticket", {"ticket_id": "TKT-9999"})
    assert foreign["structuredContent"]["error"]["message"] == missing["structuredContent"]["error"]["message"]


async def test_other_tenant_cannot_close_an_acme_ticket(client, mint):
    result = await call_tool(
        client,
        mint("other_tenant_writer"),
        "close_ticket",
        {"ticket_id": "TKT-1004", "idempotency_key": "tenant-probe-001"},
    )
    assert result["structuredContent"]["error"]["code"] == "not_found"
    still = await call_tool(client, mint("writer_valid"), "get_ticket", {"ticket_id": "TKT-1004"})
    assert still["structuredContent"]["status"] == "open"
