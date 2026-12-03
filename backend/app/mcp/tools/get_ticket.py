"""get_ticket: read-only, needs tickets.read. A ticket in another tenant is reported as not found."""

from mcp.types import CallToolResult
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ...contracts import Claims
from ...downstream.resilience import DownstreamTimeout
from ..results import fail, invalid_input, ok
from .base import ToolMeta


class GetTicketInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticket_id: str = Field(pattern=r"^TKT-[A-Za-z0-9-]{1,40}$", examples=["TKT-1001"])


META = ToolMeta(
    name="get_ticket",
    description="Read one ticket in the caller's tenant. Needs tickets.read. Reads are retried a bounded number of times.",
    input_model=GetTicketInput,
    side_effect=False,
    idempotent=True,
)


async def run(services, claims: Claims, arguments: dict) -> CallToolResult:
    try:
        args = GetTicketInput.model_validate(arguments)
    except ValidationError as exc:
        return invalid_input(exc)
    try:
        row = await services.tickets.get(claims, args.ticket_id)
    except DownstreamTimeout:
        return fail("dependency_timeout", "Ticket system missed the deadline after bounded retries")
    if row is None:
        return fail("not_found", "No such ticket in this tenant")
    return ok({**row, "opened_at": row["opened_at"].isoformat()})
