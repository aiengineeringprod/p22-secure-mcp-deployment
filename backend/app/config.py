"""Runtime configuration. Secrets come from the environment; nothing secret is committed."""

import os
from dataclasses import dataclass

SERVER_NAME = "p22-secure-ticket-mcp"
SERVER_VERSION = "1.0.0"
POLICY_VERSION = "2026-12-03.1"
PROTOCOL_VERSION = "2025-06-18"


def _flag(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    return default if raw is None else raw.strip().lower() in {"1", "true", "yes", "on"}


def _csv(name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    raw = os.getenv(name)
    if raw is None:
        return default
    return tuple(item.strip() for item in raw.split(",") if item.strip())


@dataclass(frozen=True)
class Settings:
    database_url: str
    # Transport: when true, a request that did not arrive over HTTPS is refused.
    require_https: bool = False
    trust_forwarded_proto: bool = False
    # DNS-rebinding and cross-origin controls.
    allowed_hosts: tuple[str, ...] = ("testserver", "test", "localhost", "127.0.0.1")
    allowed_origins: tuple[str, ...] = ()
    # OAuth 2.0 bearer validation. Audience binds tokens to this MCP resource.
    jwt_issuer: str = "http://local-issuer.p22.test"
    jwt_audience: str = "p22-ticket-mcp"
    jwt_leeway_seconds: int = 30
    # Fixture mode: an in-process local test issuer signs tokens. Never enable in Azure.
    fixture_issuer: bool = True
    jwks_json: str = ""
    # Rate limiting per client address.
    rate_limit_per_minute: int = 120
    # Downstream ticket system: deadline and bounded retries for reads only.
    downstream_deadline_ms: int = 500
    downstream_read_retries: int = 2
    downstream_slow_seconds: float = 1.0
    downstream_service_token: str = "fixture-service-token-not-a-secret"
    max_concurrent_tool_calls: int = 8

    @classmethod
    def from_env(cls) -> "Settings":
        fixture = _flag("FIXTURE_ISSUER", True)
        token = os.getenv("DOWNSTREAM_SERVICE_TOKEN", "")
        if not fixture and not token:
            raise ValueError("DOWNSTREAM_SERVICE_TOKEN must be set when FIXTURE_ISSUER is false")
        return cls(
            database_url=os.getenv("DATABASE_URL", "postgresql+asyncpg://p22@localhost:5432/p22"),
            require_https=_flag("REQUIRE_HTTPS", False),
            trust_forwarded_proto=_flag("TRUST_FORWARDED_PROTO", False),
            allowed_hosts=_csv("ALLOWED_HOSTS", ("localhost", "127.0.0.1")),
            allowed_origins=_csv("ALLOWED_ORIGINS", ()),
            jwt_issuer=os.getenv("JWT_ISSUER", "http://local-issuer.p22.test"),
            jwt_audience=os.getenv("JWT_AUDIENCE", "p22-ticket-mcp"),
            jwt_leeway_seconds=int(os.getenv("JWT_LEEWAY_SECONDS", "30")),
            fixture_issuer=fixture,
            jwks_json=os.getenv("JWT_JWKS_JSON", ""),
            rate_limit_per_minute=int(os.getenv("RATE_LIMIT_PER_MINUTE", "120")),
            downstream_deadline_ms=int(os.getenv("DOWNSTREAM_DEADLINE_MS", "500")),
            downstream_read_retries=int(os.getenv("DOWNSTREAM_READ_RETRIES", "2")),
            downstream_service_token=token or "fixture-service-token-not-a-secret",
        )
