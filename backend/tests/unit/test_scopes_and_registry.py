"""Scope map is the single source for tool metadata, and tool inputs refuse unknown or tenant fields."""

import pytest
from pydantic import ValidationError

from app.mcp.tools import TOOL_MODULES, TOOLS_BY_NAME
from app.mcp.tools.close_ticket import CloseTicketInput
from app.mcp.tools.get_ticket import GetTicketInput
from app.mcp.tools.search_tickets import SearchTicketsInput
from app.security.scopes import TOOL_SCOPES, check_scope, required_scope


def test_every_registered_tool_has_a_scope_and_meta_matches_the_map():
    assert {m.META.name for m in TOOL_MODULES} == set(TOOL_SCOPES)
    for module in TOOL_MODULES:
        assert module.META.scope == TOOL_SCOPES[module.META.name]


def test_reader_may_search_and_get_but_not_close():
    assert check_scope(["tickets.read"], "search_tickets").allowed
    assert check_scope(["tickets.read"], "get_ticket").allowed
    denied = check_scope(["tickets.read"], "close_ticket")
    assert not denied.allowed
    assert denied.code == "INSUFFICIENT_SCOPE"
    assert denied.http_status == 403


def test_unknown_tool_is_denied_by_default_even_with_every_scope():
    decision = check_scope(["tickets.read", "tickets.write", "ops.read"], "drop_database")
    assert not decision.allowed
    assert decision.code == "NOT_FOUND"
    assert required_scope("drop_database") is None


def test_search_refuses_a_tenant_argument():
    # Tenant comes from the verified token. A model or client cannot pick another tenant.
    with pytest.raises(ValidationError):
        SearchTicketsInput.model_validate({"tenant_id": "other-tenant"})


@pytest.mark.parametrize(
    ("model", "payload"),
    [
        (SearchTicketsInput, {"limit": 0}),
        (SearchTicketsInput, {"limit": 51}),
        (SearchTicketsInput, {"status": "archived"}),
        (SearchTicketsInput, {"query": ""}),
        (SearchTicketsInput, {"query": "x" * 121}),
        (GetTicketInput, {"ticket_id": "1001"}),
        (GetTicketInput, {"ticket_id": "TKT-1001; DROP"}),
        (CloseTicketInput, {"ticket_id": "TKT-1002", "idempotency_key": "short"}),
        (CloseTicketInput, {"ticket_id": "TKT-1002", "idempotency_key": "k" * 65}),
    ],
)
def test_boundary_and_negative_inputs_are_rejected(model, payload):
    base = {"ticket_id": "TKT-1002", "idempotency_key": "close-1002-a"} if model is CloseTicketInput else {}
    with pytest.raises(ValidationError):
        model.model_validate({**base, **payload})


@pytest.mark.parametrize(
    ("model", "payload"),
    [
        (SearchTicketsInput, {}),
        (SearchTicketsInput, {"limit": 1, "status": "open", "query": "p"}),
        (SearchTicketsInput, {"limit": 50, "query": "x" * 120}),
        (GetTicketInput, {"ticket_id": "TKT-1001"}),
        (CloseTicketInput, {"ticket_id": "TKT-1002", "idempotency_key": "k" * 8}),
        (CloseTicketInput, {"ticket_id": "TKT-1002", "idempotency_key": "k" * 64}),
    ],
)
def test_boundary_and_positive_inputs_are_accepted(model, payload):
    base = {"ticket_id": "TKT-1002", "idempotency_key": "close-1002-a"} if model is CloseTicketInput else {}
    model.model_validate({**base, **payload})


def test_tool_lookup_by_name():
    assert set(TOOLS_BY_NAME) == {"search_tickets", "get_ticket", "close_ticket"}
    assert TOOLS_BY_NAME["close_ticket"].META.side_effect is True
    assert TOOLS_BY_NAME["search_tickets"].META.side_effect is False
