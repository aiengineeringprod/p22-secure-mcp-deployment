"""Tool registry. One file per tool; the registry is what tools/list and the capabilities endpoint expose."""

from . import close_ticket, get_ticket, search_tickets

TOOL_MODULES = [search_tickets, get_ticket, close_ticket]
TOOLS_BY_NAME = {module.META.name: module for module in TOOL_MODULES}
