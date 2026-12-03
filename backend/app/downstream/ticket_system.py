"""Adapter for the downstream ticket system. Every call is made with the service credential, never the caller's token.

The remote boundary is simulated in-process: it checks the service Authorization header on every call,
applies the deadline policy from resilience.py, and honours two fixture ids so failure paths can be shown:
ids ending in -SLOW exceed the deadline, and ids ending in -UNKNOWN apply the change but lose the acknowledgement.
"""

import asyncio
from typing import Any

from ..config import Settings
from ..contracts import Claims
from ..db import Store
from ..mcp.context import current_raw_token
from ..security.passthrough import assert_no_passthrough, build_downstream_headers
from .resilience import UnknownRemoteOutcome, read_with_budget, write_once


class DownstreamRejected(RuntimeError):
    """The remote refused the service credential. This is a configuration error, not a user error."""


class RemoteAckLost(RuntimeError):
    """The change was applied remotely but no acknowledgement arrived."""


class TicketSystem:
    def __init__(self, store: Store, settings: Settings):
        self.store = store
        self.settings = settings

    def _headers(self, claims: Claims) -> dict[str, str]:
        headers = build_downstream_headers(self.settings.downstream_service_token, claims.subject)
        assert_no_passthrough(headers, current_raw_token.get())
        return headers

    def _remote_authorize(self, headers: dict[str, str]) -> None:
        if headers.get("Authorization") != f"Bearer {self.settings.downstream_service_token}":
            raise DownstreamRejected("service credential rejected")

    async def search(self, claims: Claims, status: str | None, query: str | None, limit: int) -> list[dict[str, Any]]:
        headers = self._headers(claims)

        async def remote() -> list[dict[str, Any]]:
            self._remote_authorize(headers)
            return await self.store.search_tickets(claims.tenant_id, status, query, limit)

        return await read_with_budget(
            "search_tickets", remote, self.settings.downstream_deadline_ms, self.settings.downstream_read_retries
        )

    async def get(self, claims: Claims, ticket_id: str) -> dict[str, Any] | None:
        headers = self._headers(claims)

        async def remote() -> dict[str, Any] | None:
            self._remote_authorize(headers)
            if ticket_id.endswith("-SLOW"):
                await asyncio.sleep(self.settings.downstream_slow_seconds)
            return await self.store.get_ticket(claims.tenant_id, ticket_id)

        return await read_with_budget(
            "get_ticket", remote, self.settings.downstream_deadline_ms, self.settings.downstream_read_retries
        )

    async def close(self, claims: Claims, ticket_id: str) -> dict[str, Any] | None:
        headers = self._headers(claims)

        async def remote() -> dict[str, Any] | None:
            self._remote_authorize(headers)
            if ticket_id.endswith("-SLOW"):
                await asyncio.sleep(self.settings.downstream_slow_seconds)
            row = await self.store.close_ticket(claims.tenant_id, ticket_id)
            if row is not None and ticket_id.endswith("-UNKNOWN"):
                raise RemoteAckLost("applied, acknowledgement lost")
            return row

        return await write_once(remote, self.settings.downstream_deadline_ms)


__all__ = ["DownstreamRejected", "RemoteAckLost", "TicketSystem", "UnknownRemoteOutcome"]
