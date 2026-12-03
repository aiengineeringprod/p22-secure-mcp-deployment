"""FastAPI application: the MCP endpoint, REST routes, operations endpoints and fixture-only helpers.

Every protected route goes through the same gate (TLS, origin, rate, token). Fixture-only routes
(/api/v1/fixtures/*, /api/v1/gate/trace) exist only when FIXTURE_ISSUER is on and return 404 otherwise.
"""

import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import Depends, FastAPI, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from jwt import PyJWKSet
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError

from .config import POLICY_VERSION, PROTOCOL_VERSION, SERVER_NAME, SERVER_VERSION, Settings
from .contracts import (
    CONTRACT_VERSION,
    ERROR_TAXONOMY,
    AuditEvent,
    Capabilities,
    Claims,
    ControlView,
    DomainError,
    ErrorResponse,
    GateStage,
    GateTraceRequest,
    GateTraceResponse,
    HealthStatus,
    SessionView,
    TaxonomyEntry,
    TicketView,
    ToolSummary,
)
from .db import Store
from .downstream.ticket_system import TicketSystem
from .gate import Gate, RequestFacts, fill_skipped
from .mcp.context import current_claims, current_raw_token, current_request_id
from .mcp.server import build_server
from .mcp.tools import TOOL_MODULES
from .mcp.transport import McpPassthrough, make_session_manager
from .security.audit import subject_hash
from .security.issuer import SCENARIOS, LocalTestIssuer
from .security.jwt_validator import JwtValidator
from .security.rate_limit import TokenBucket
from .security.scopes import OPS_SCOPE
from .security.stage import Decision
from .security.tls import HSTS_VALUE
from .services import Services
from .telemetry import configure_tracing

logger = logging.getLogger("p22")

SOURCE_MODULES = {
    "gate": "gate.py",
    "tls": "security/tls.py",
    "origin": "security/origin.py",
    "rate_limit": "security/rate_limit.py",
    "bearer": "security/bearer.py",
    "jwt_validator": "security/jwt_validator.py",
    "scopes": "security/scopes.py",
    "passthrough": "security/passthrough.py",
    "redaction": "security/redaction.py",
    "server": "mcp/server.py",
    "transport": "mcp/transport.py",
    "tool_search_tickets": "mcp/tools/search_tickets.py",
    "tool_close_ticket": "mcp/tools/close_ticket.py",
    "resilience": "downstream/resilience.py",
    "ticket_system": "downstream/ticket_system.py",
    "store": "db.py",
    "main": "main.py",
}

CONTROLS = [
    ControlView(
        control="Transport security (TLS)",
        stage="tls",
        file="app/security/tls.py",
        summary="Refuses plaintext when REQUIRE_HTTPS is on; sends HSTS; trusts X-Forwarded-Proto only behind the ingress.",
    ),
    ControlView(
        control="Origin and Host allowlist",
        stage="origin",
        file="app/security/origin.py",
        summary="Blocks DNS rebinding (Host must be allowlisted) and cross-site browser requests (Origin must be allowlisted).",
    ),
    ControlView(
        control="Rate limiting",
        stage="rate",
        file="app/security/rate_limit.py",
        summary="Per-client token bucket that runs before token validation.",
    ),
    ControlView(
        control="OAuth 2.0 bearer validation",
        stage="token",
        file="app/security/jwt_validator.py",
        summary="RS256 only; issuer, audience, expiry, required claims and signature checked before any claim is trusted.",
    ),
    ControlView(
        control="Bearer extraction",
        stage="token",
        file="app/security/bearer.py",
        summary="Accepts only one Authorization: Bearer token. Query-string tokens are never read.",
    ),
    ControlView(
        control="Scoped tool access",
        stage="scope",
        file="app/security/scopes.py",
        summary="Each tool maps to one scope. Unknown tools are denied by default.",
    ),
    ControlView(
        control="No token passthrough",
        stage="tool",
        file="app/security/passthrough.py",
        summary="Downstream calls use the service credential and a verified subject header. The caller token is never forwarded.",
    ),
    ControlView(
        control="Redaction",
        stage="tool",
        file="app/security/redaction.py",
        summary="Removes tokens and secret-named fields from logs, spans and audit detail.",
    ),
    ControlView(
        control="Audit identity",
        stage="tool",
        file="app/security/audit.py",
        summary="Subjects are stored as truncated hashes; audit rows hold no token or ticket text.",
    ),
]


class FixtureTokenRequest(BaseModel):
    scenario: Literal[
        "reader_valid",
        "writer_valid",
        "other_tenant_writer",
        "ops_valid",
        "expired",
        "wrong_audience",
        "wrong_issuer",
        "forged_signature",
        "alg_none",
        "no_tenant_claim",
    ] = Field(default="reader_valid", examples=["writer_valid"])
    subject: str = Field(default="svc-analyst-01", min_length=1, max_length=64, examples=["svc-analyst-01"])


class FixtureTokenResponse(BaseModel):
    scenario: str
    token: str = Field(description="A bearer token for fixture use only.")
    scope: str
    tenant_id: str | None
    note: str


def _forwarded(request: Request) -> str | None:
    return request.headers.get("x-forwarded-proto")


def _facts(request: Request, authorization: str | None) -> RequestFacts:
    return RequestFacts(
        scheme=request.url.scheme,
        host=request.headers.get("host"),
        origin=request.headers.get("origin"),
        forwarded_proto=_forwarded(request),
        authorization=authorization,
        client_key=request.client.host if request.client else "unknown",
    )


def _challenge(request: Request, error: str | None = None, scope: str | None = None) -> dict[str, str]:
    base = str(request.base_url).rstrip("/")
    parts = ['Bearer realm="p22"', f'resource_metadata="{base}/.well-known/oauth-protected-resource"']
    if error:
        parts.append(f'error="{error}"')
    if scope:
        parts.append(f'scope="{scope}"')
    return {"WWW-Authenticate": ", ".join(parts)}


async def _audit_denial(request: Request, decision: Decision, tool: str) -> None:
    await request.app.state.services.store.record_audit(
        tenant_id=None,
        subject_hash=subject_hash(None),
        request_id=request.state.request_id,
        tool=tool,
        stage=decision.stage,
        decision="deny",
        code=decision.code,
    )


async def admit(request: Request) -> Claims:
    """Run the HTTP-level gate for a protected route and return verified claims, or raise a denial."""
    authorization = request.headers.get("authorization")
    result = request.app.state.gate.admit(_facts(request, authorization))
    denial = result.denial
    if denial is not None:
        await _audit_denial(request, denial, request.url.path)
        headers: dict[str, str] = {}
        if denial.code == "RATE_LIMITED":
            headers["Retry-After"] = str(result.retry_after)
        elif denial.http_status == 401:
            headers = _challenge(request, error="invalid_token" if authorization else None)
        raise DomainError(denial.http_status or 403, denial.code or "DENIED", denial.reason, headers)
    assert result.claims is not None and result.token is not None
    request.state.claims = result.claims
    request.state.raw_token = result.token
    current_claims.set(result.claims)
    current_raw_token.set(result.token)
    current_request_id.set(request.state.request_id)
    return result.claims


async def authenticated(request: Request) -> Claims:
    return await admit(request)


Caller = Annotated[Claims, Depends(authenticated)]


async def require_scope(request: Request, claims: Claims, scope: str) -> None:
    """Route-level scope check for REST routes. A denial is audited like a tool denial."""
    if scope in claims.scopes:
        return
    await request.app.state.services.store.record_audit(
        tenant_id=claims.tenant_id,
        subject_hash=subject_hash(claims.subject),
        request_id=request.state.request_id,
        tool=request.url.path,
        stage="scope",
        decision="deny",
        code="INSUFFICIENT_SCOPE",
    )
    raise DomainError(
        403, "INSUFFICIENT_SCOPE", f"Token lacks {scope}", _challenge(request, "insufficient_scope", scope)
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    configured = settings or Settings.from_env()
    issuer = LocalTestIssuer(configured) if configured.fixture_issuer else None
    if issuer is not None:
        jwks = PyJWKSet.from_dict(issuer.jwks())
    elif configured.jwks_json:
        jwks = PyJWKSet.from_dict(json.loads(configured.jwks_json))
    else:
        jwks = None  # no keys configured: every token is refused as unknown_key
    validator = JwtValidator(configured, jwks)
    bucket = TokenBucket(configured.rate_limit_per_minute)
    gate = Gate(configured, validator, bucket)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        store = Store(configured.database_url, POLICY_VERSION)
        tickets = TicketSystem(store, configured)
        services = Services(settings=configured, store=store, tickets=tickets)
        app.state.services = services
        app.state.mcp_manager = make_session_manager(build_server(services, store))
        provider = configure_tracing()
        try:
            await store.initialize()
            await store.seed()
            async with app.state.mcp_manager.run():
                yield
        finally:
            await store.close()
            provider.shutdown()

    app = FastAPI(
        title="P22 | Secure MCP Deployment",
        version=SERVER_VERSION,
        description=(
            "A remote MCP server hardened for deployment. The MCP endpoint is POST /mcp (streamable HTTP, "
            "JSON-RPC 2.0), documented below as an operation. Every protected request passes TLS, origin, "
            "rate, token and scope checks in that order. Tokens are OAuth 2.0 bearer JWTs validated for issuer, "
            "audience, expiry and signature. The server never forwards the caller's token downstream. "
            "Errors use {error:{code,message}, request_id}."
        ),
        lifespan=lifespan,
        responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422, 429, 500)},
        swagger_ui_parameters={"persistAuthorization": False},
        openapi_tags=[
            {"name": "MCP", "description": "The Model Context Protocol endpoint (JSON-RPC 2.0 over HTTP)."},
            {"name": "Security", "description": "Protected-resource metadata and the request-path trace."},
            {"name": "Capabilities", "description": "Tools, scopes and the audience this server accepts."},
            {"name": "Tickets", "description": "Tenant-scoped ticket reads for the console."},
            {"name": "Audit", "description": "Audit events for the caller's tenant (ops.read)."},
            {"name": "Contracts", "description": "Error taxonomy and the control inventory."},
            {"name": "Fixtures", "description": "Fixture-only token minting. Disabled outside fixture mode."},
            {"name": "Knowledge", "description": "Allowlisted learning source."},
            {"name": "Operations", "description": "Health, readiness and metrics."},
        ],
    )
    app.state.settings = configured
    app.state.issuer = issuer
    app.state.validator = validator
    app.state.bucket = bucket
    app.state.gate = gate

    @app.middleware("http")
    async def correlation(request: Request, call_next):
        request.state.request_id = str(uuid4())
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        if configured.require_https:
            response.headers["Strict-Transport-Security"] = HSTS_VALUE
        return response

    def error_response(request: Request, status: int, code: str, message: str, headers=None):
        return JSONResponse(
            status_code=status,
            content={
                "error": {"code": code, "message": message},
                "request_id": getattr(request.state, "request_id", str(uuid4())),
            },
            headers=headers,
        )

    @app.exception_handler(DomainError)
    async def domain_error(request: Request, exc: DomainError):
        logger.warning("request_rejected code=%s request_id=%s", exc.code, request.state.request_id)
        return error_response(request, exc.status, exc.code, exc.message, exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        fields = ", ".join(".".join(map(str, error["loc"])) for error in exc.errors())
        return error_response(request, 422, "VALIDATION_FAILED", f"Invalid fields: {fields}")

    @app.exception_handler(Exception)
    async def internal_error(request: Request, exc: Exception):
        logger.error("request_failed type=%s request_id=%s", type(exc).__name__, request.state.request_id)
        return error_response(request, 500, "INTERNAL_FAILURE", "See server logs using request_id")

    @app.get("/health/live", tags=["Operations"], summary="Process liveness", response_model=HealthStatus)
    async def live() -> HealthStatus:
        return HealthStatus(status="alive", version=SERVER_VERSION, contract=CONTRACT_VERSION)

    @app.get("/health/ready", tags=["Operations"], summary="Database readiness")
    async def ready(request: Request) -> dict[str, str]:
        try:
            await request.app.state.services.store.ready()
        except (SQLAlchemyError, OSError, TimeoutError) as exc:
            logger.error("readiness_failed type=%s", type(exc).__name__)
            raise DomainError(503, "DATABASE_UNAVAILABLE", "Database is not ready") from exc
        return {"status": "ready"}

    @app.get(
        "/.well-known/oauth-protected-resource",
        tags=["Security"],
        summary="OAuth 2.0 protected-resource metadata (RFC 9728)",
    )
    async def protected_resource(request: Request) -> dict:
        base = str(request.base_url).rstrip("/")
        return {
            "resource": configured.jwt_audience,
            "resource_documentation": f"{base}/docs",
            "authorization_servers": [configured.jwt_issuer],
            "bearer_methods_supported": ["header"],
            "scopes_supported": ["tickets.read", "tickets.write", OPS_SCOPE],
        }

    @app.post(
        "/mcp",
        tags=["MCP"],
        summary="MCP endpoint (streamable HTTP, JSON-RPC 2.0)",
        description=(
            "Send one JSON-RPC 2.0 message per POST with Authorization: Bearer <token>. The gate runs TLS, "
            "origin, rate and token checks here; the tool's scope is checked inside tools/call. Denied tool "
            "calls return a result with isError=true and a taxonomy code. Stateless mode, no session header."
        ),
        responses={
            200: {"description": "JSON-RPC response. Tool outcomes are inside result.content and isError."},
            401: {"model": ErrorResponse, "description": "Missing, malformed, forged, expired or wrong-audience token"},
            403: {"model": ErrorResponse, "description": "Origin, Host or TLS refused"},
            429: {"model": ErrorResponse, "description": "Rate limit exceeded; see Retry-After"},
        },
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {
                    "application/json": {
                        "examples": {
                            "tools_list": {
                                "summary": "List tools",
                                "value": {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                            },
                            "search_tickets": {
                                "summary": "Call search_tickets",
                                "value": {
                                    "jsonrpc": "2.0",
                                    "id": 2,
                                    "method": "tools/call",
                                    "params": {
                                        "name": "search_tickets",
                                        "arguments": {"query": "password", "limit": 5},
                                    },
                                },
                            },
                        }
                    }
                },
            }
        },
    )
    async def mcp_endpoint(request: Request) -> Response:
        await admit(request)
        return McpPassthrough(request.app.state.mcp_manager)

    @app.get(
        "/api/v1/session",
        tags=["Security"],
        summary="Identity the gate accepted for this token",
        response_model=SessionView,
        responses={401: {"model": ErrorResponse}},
    )
    async def session(claims: Caller) -> SessionView:
        return SessionView(
            subject=claims.subject,
            tenant_id=claims.tenant_id,
            scopes=claims.scopes,
            audience=claims.audience,
            expires_at=claims.expires_at,
        )

    @app.get(
        "/api/v1/capabilities",
        tags=["Capabilities"],
        summary="Tools, required scopes and the audience this server accepts",
        response_model=Capabilities,
        responses={401: {"model": ErrorResponse}},
    )
    async def capabilities(claims: Caller) -> Capabilities:
        return Capabilities(
            server_name=SERVER_NAME,
            server_version=SERVER_VERSION,
            protocol_version=PROTOCOL_VERSION,
            policy_version=POLICY_VERSION,
            endpoint="/mcp",
            audience=configured.jwt_audience,
            tools=[ToolSummary(**module.META.summary()) for module in TOOL_MODULES],
        )

    @app.get(
        "/api/v1/tickets",
        tags=["Tickets"],
        summary="Tickets in the caller's tenant (tickets.read)",
        response_model=list[TicketView],
        responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    )
    async def list_tickets(
        request: Request,
        claims: Caller,
        status: Annotated[Literal["open", "closed", "any"], Query()] = "any",
        limit: Annotated[int, Query(ge=1, le=50)] = 20,
    ) -> list[TicketView]:
        await require_scope(request, claims, "tickets.read")
        rows = await request.app.state.services.tickets.search(claims, None if status == "any" else status, None, limit)
        return [TicketView(**row) for row in rows]

    @app.get(
        "/api/v1/audit",
        tags=["Audit"],
        summary="Audit events for the caller's tenant (ops.read)",
        response_model=list[AuditEvent],
        responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
    )
    async def audit(
        request: Request, claims: Caller, limit: Annotated[int, Query(ge=1, le=200)] = 50
    ) -> list[AuditEvent]:
        await require_scope(request, claims, OPS_SCOPE)
        rows = await request.app.state.services.store.list_audit(claims.tenant_id, limit)
        return [AuditEvent(**row) for row in rows]

    @app.get(
        "/api/v1/controls",
        tags=["Contracts"],
        summary="Inventory of security controls and the file that implements each",
        response_model=list[ControlView],
    )
    async def controls() -> list[ControlView]:
        return CONTROLS

    @app.get(
        "/api/v1/taxonomy",
        tags=["Contracts"],
        summary="Normalised error taxonomy",
        response_model=list[TaxonomyEntry],
    )
    async def taxonomy() -> list[TaxonomyEntry]:
        return [
            TaxonomyEntry(category=c, retryable=r, http_status=s, meaning=m) for c, (r, s, m) in ERROR_TAXONOMY.items()
        ]

    @app.post(
        "/api/v1/fixtures/tokens",
        tags=["Fixtures"],
        summary="Mint a fixture token for a named scenario (fixture mode only)",
        response_model=FixtureTokenResponse,
        responses={404: {"model": ErrorResponse, "description": "Fixture issuer is disabled"}},
    )
    async def fixture_token(body: FixtureTokenRequest) -> FixtureTokenResponse:
        if issuer is None:
            raise DomainError(404, "NOT_FOUND", "Fixture issuer is disabled in this configuration")
        spec = SCENARIOS[body.scenario]
        return FixtureTokenResponse(
            scenario=body.scenario,
            token=issuer.mint(body.scenario, subject=body.subject),
            scope=spec["scope"],
            tenant_id=spec.get("tenant_id"),
            note="Fixture-only token signed by the local test issuer. Not a secret.",
        )

    @app.post(
        "/api/v1/gate/trace",
        tags=["Security"],
        summary="Run a synthetic request through the real gate and report each stage (fixture mode only)",
        response_model=GateTraceResponse,
        responses={404: {"model": ErrorResponse, "description": "Fixture issuer is disabled"}},
    )
    async def trace(body: GateTraceRequest) -> GateTraceResponse:
        if issuer is None:
            raise DomainError(404, "NOT_FOUND", "Fixture issuer is disabled in this configuration")
        authorization = None
        if body.token_scenario != "none":
            if body.token_scenario not in SCENARIOS:
                raise DomainError(422, "VALIDATION_FAILED", "Unknown token scenario")
            authorization = f"Bearer {issuer.mint(body.token_scenario)}"
        facts = RequestFacts(
            scheme=body.scheme,
            host=body.host,
            origin=body.origin,
            forwarded_proto=None,
            authorization=authorization,
            client_key="request-path-trace",
        )
        admission = gate.trace(facts, body.tool, require_https=True if body.profile == "hardened" else None)
        pairs = fill_skipped(admission.decisions)
        stages = [
            GateStage(
                name=name,
                decision="skipped" if decision is None else ("allow" if decision.allowed else "deny"),
                code=None if decision is None else decision.code,
                http_status=None if decision is None else decision.http_status,
                reason="Not reached: an earlier stage stopped the request" if decision is None else decision.reason,
            )
            for name, decision in pairs
        ]
        denial = admission.denial
        return GateTraceResponse(
            outcome="deny" if denial else "allow",
            denied_at=denial.stage if denial else None,  # type: ignore[arg-type]
            stages=stages,
            policy_version=POLICY_VERSION,
        )

    @app.get("/api/v1/code/{module}", tags=["Knowledge"], summary="Allowlisted learning source")
    async def code(module: str) -> dict[str, str]:
        if module not in SOURCE_MODULES:
            raise DomainError(404, "MODULE_NOT_FOUND", f"Choose one of: {', '.join(SOURCE_MODULES)}")
        path = Path(__file__).parent / SOURCE_MODULES[module]
        return {"module": f"app/{SOURCE_MODULES[module]}", "source": path.read_text()}

    @app.get("/metrics", tags=["Operations"], summary="Prometheus metrics (ops.read)")
    async def metrics(request: Request, claims: Caller) -> Response:
        await require_scope(request, claims, OPS_SCOPE)
        return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})

    return app


app = create_app()
