"""close_ticket: a side effect, needs tickets.write. Idempotent by key; a lost acknowledgement is never retried.

Replaying the same key with the same ticket returns the stored result. Reusing the key for a different
ticket is a conflict. A write that times out or loses its acknowledgement is unknown_remote_outcome.
"""

import hashlib

from mcp.types import CallToolResult
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ...contracts import Claims
from ...downstream.resilience import UnknownRemoteOutcome
from ...downstream.ticket_system import RemoteAckLost
from ..results import fail, invalid_input, ok
from .base import ToolMeta


class CloseTicketInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticket_id: str = Field(pattern=r"^TKT-[A-Za-z0-9-]{1,40}$", examples=["TKT-1002"])
    idempotency_key: str = Field(min_length=8, max_length=64, examples=["close-1002-attempt-1"])


META = ToolMeta(
    name="close_ticket",
    description=(
        "Close an open ticket in the caller's tenant. Needs tickets.write. Side effect: pass an "
        "idempotency_key and reuse it only when retrying the same request."
    ),
    input_model=CloseTicketInput,
    side_effect=True,
    idempotent=True,
)


async def run(services, claims: Claims, arguments: dict) -> CallToolResult:
    try:
        args = CloseTicketInput.model_validate(arguments)
    except ValidationError as exc:
        return invalid_input(exc)
    request_hash = hashlib.sha256(args.ticket_id.encode()).hexdigest()
    stored = await services.store.get_idempotent(claims.tenant_id, args.idempotency_key)
    if stored is not None:
        stored_hash, response = stored
        if stored_hash != request_hash:
            return fail("conflict", "Idempotency key was already used for a different ticket")
        return ok({**response, "replayed": True})
    current = await services.tickets.get(claims, args.ticket_id)
    if current is None:
        return fail("not_found", "No such ticket in this tenant")
    if current["status"] == "closed":
        return fail("conflict", "Ticket is already closed")
    try:
        row = await services.tickets.close(claims, args.ticket_id)
    except (UnknownRemoteOutcome, RemoteAckLost):
        return fail(
            "unknown_remote_outcome",
            "The close may have happened but no acknowledgement arrived. Read the ticket to reconcile; do not retry.",
        )
    if row is None:
        return fail("conflict", "Ticket changed state before the close was applied")
    response = {"ticket_id": args.ticket_id, "status": "closed", "replayed": False}
    await services.store.put_idempotent(claims.tenant_id, args.idempotency_key, request_hash, response)
    return ok(response)
