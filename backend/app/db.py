"""Tenant-scoped persistence: tickets, idempotency records and audit events (PostgreSQL, SQLAlchemy async)."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

SCHEMA_PATH = Path(__file__).parent / "schema.sql"
FIXTURE_PATH = Path(__file__).parent.parent / "fixtures" / "tickets.json"


class Store:
    def __init__(self, database_url: str, policy_version: str):
        self.policy_version = policy_version
        self.engine: AsyncEngine = create_async_engine(database_url, pool_pre_ping=True)

    async def initialize(self) -> None:
        statements = [s.strip() for s in SCHEMA_PATH.read_text().split(";") if s.strip()]
        async with self.engine.begin() as conn:
            for statement in statements:
                lines = [line for line in statement.splitlines() if not line.strip().startswith("--")]
                await conn.execute(sa.text("\n".join(lines)))

    async def seed(self) -> None:
        tickets = json.loads(FIXTURE_PATH.read_text())
        async with self.engine.begin() as conn:
            for ticket in tickets:
                await conn.execute(
                    sa.text(
                        "insert into tickets (ticket_id, tenant_id, title, status, priority, body) "
                        "values (:ticket_id, :tenant_id, :title, :status, :priority, :body) "
                        "on conflict (ticket_id) do nothing"
                    ),
                    ticket,
                )

    async def ready(self) -> None:
        async with self.engine.connect() as conn:
            await conn.execute(sa.text("select 1"))

    async def close(self) -> None:
        await self.engine.dispose()

    async def search_tickets(
        self, tenant_id: str, status: str | None, query: str | None, limit: int
    ) -> list[dict[str, Any]]:
        sql = "select ticket_id, title, status, priority, body, opened_at from tickets where tenant_id = :tenant_id"
        params: dict[str, Any] = {"tenant_id": tenant_id, "limit": limit}
        if status:
            sql += " and status = :status"
            params["status"] = status
        if query:
            sql += " and (title ilike :q or body ilike :q)"
            params["q"] = f"%{query}%"
        sql += " order by ticket_id limit :limit"
        async with self.engine.connect() as conn:
            rows = (await conn.execute(sa.text(sql), params)).mappings().all()
        return [dict(row) for row in rows]

    async def get_ticket(self, tenant_id: str, ticket_id: str) -> dict[str, Any] | None:
        async with self.engine.connect() as conn:
            row = (
                (
                    await conn.execute(
                        sa.text(
                            "select ticket_id, title, status, priority, body, opened_at from tickets "
                            "where tenant_id = :tenant_id and ticket_id = :ticket_id"
                        ),
                        {"tenant_id": tenant_id, "ticket_id": ticket_id},
                    )
                )
                .mappings()
                .first()
            )
        return dict(row) if row else None

    async def close_ticket(self, tenant_id: str, ticket_id: str) -> dict[str, Any] | None:
        async with self.engine.begin() as conn:
            row = (
                (
                    await conn.execute(
                        sa.text(
                            "update tickets set status = 'closed', closed_at = now() "
                            "where tenant_id = :tenant_id and ticket_id = :ticket_id and status = 'open' "
                            "returning ticket_id, title, status, priority, body, opened_at"
                        ),
                        {"tenant_id": tenant_id, "ticket_id": ticket_id},
                    )
                )
                .mappings()
                .first()
            )
        return dict(row) if row else None

    async def get_idempotent(self, tenant_id: str, key: str) -> tuple[str, dict[str, Any]] | None:
        async with self.engine.connect() as conn:
            row = (
                await conn.execute(
                    sa.text(
                        "select request_hash, response from idempotency_records "
                        "where tenant_id = :tenant_id and idempotency_key = :key"
                    ),
                    {"tenant_id": tenant_id, "key": key},
                )
            ).first()
        return (row[0], row[1]) if row else None

    async def put_idempotent(self, tenant_id: str, key: str, request_hash: str, response: dict[str, Any]) -> None:
        async with self.engine.begin() as conn:
            await conn.execute(
                sa.text(
                    "insert into idempotency_records (tenant_id, idempotency_key, request_hash, response) "
                    "values (:tenant_id, :key, :request_hash, cast(:response as jsonb)) "
                    "on conflict do nothing"
                ),
                {
                    "tenant_id": tenant_id,
                    "key": key,
                    "request_hash": request_hash,
                    "response": json.dumps(response, default=str),
                },
            )

    async def record_audit(
        self,
        *,
        tenant_id: str | None,
        subject_hash: str,
        request_id: str,
        tool: str,
        stage: str,
        decision: str,
        code: str | None,
    ) -> None:
        async with self.engine.begin() as conn:
            await conn.execute(
                sa.text(
                    "insert into audit_events (tenant_id, subject_hash, request_id, tool, stage, decision, "
                    "code, policy_version) values (:tenant_id, :subject_hash, :request_id, :tool, :stage, "
                    ":decision, :code, :policy_version)"
                ),
                {
                    "tenant_id": tenant_id,
                    "subject_hash": subject_hash,
                    "request_id": request_id,
                    "tool": tool,
                    "stage": stage,
                    "decision": decision,
                    "code": code,
                    "policy_version": self.policy_version,
                },
            )

    async def list_audit(self, tenant_id: str, limit: int) -> list[dict[str, Any]]:
        async with self.engine.connect() as conn:
            rows = (
                (
                    await conn.execute(
                        sa.text(
                            "select id, tenant_id, subject_hash, request_id, tool, stage, decision, code, "
                            "policy_version, created_at from audit_events where tenant_id = :tenant_id "
                            "order by id desc limit :limit"
                        ),
                        {"tenant_id": tenant_id, "limit": limit},
                    )
                )
                .mappings()
                .all()
            )
        return [dict(row) for row in rows]


def utcnow() -> datetime:
    return datetime.now(UTC)
