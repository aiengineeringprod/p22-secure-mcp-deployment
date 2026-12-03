"""Scoped tool access. Each tool needs exactly one scope; an unknown tool is denied (deny by default).

This is the single source of truth: the MCP tool metadata and the gate both read TOOL_SCOPES.
"""

from .stage import Decision

TOOL_SCOPES: dict[str, str] = {
    "search_tickets": "tickets.read",
    "get_ticket": "tickets.read",
    "close_ticket": "tickets.write",
}
OPS_SCOPE = "ops.read"


def required_scope(tool: str) -> str | None:
    return TOOL_SCOPES.get(tool)


def check_scope(granted: list[str] | tuple[str, ...], tool: str) -> Decision:
    needed = required_scope(tool)
    if needed is None:
        return Decision.deny("scope", "NOT_FOUND", 404, f"No scope is defined for unknown tool {tool}")
    if needed in granted:
        return Decision.allow("scope", f"Token carries {needed}, which {tool} needs")
    return Decision.deny("scope", "INSUFFICIENT_SCOPE", 403, f"Token lacks {needed}; {tool} needs it")
