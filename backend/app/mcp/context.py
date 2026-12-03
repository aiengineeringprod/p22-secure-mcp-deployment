"""Request-scoped identity, set by the HTTP layer after the gate admits a request.

Tenant and scopes come only from the verified token. The raw token is kept only so the downstream guard
can prove it is never forwarded.
"""

from contextvars import ContextVar

from ..contracts import Claims

current_claims: ContextVar[Claims | None] = ContextVar("current_claims", default=None)
current_raw_token: ContextVar[str | None] = ContextVar("current_raw_token", default=None)
current_request_id: ContextVar[str] = ContextVar("current_request_id", default="")
