"""The request path: TLS -> origin -> rate -> token -> scope -> tool.

Each control lives in app/security/. This module only orders them, stops at the first denial, records
metrics and spans, and returns the stage decisions. The MCP endpoint, the REST routes and the console's
request-path trace all call this one pipeline, so the animation shows what enforcement really does.
"""

from dataclasses import dataclass, field, replace

from .config import Settings
from .contracts import Claims
from .security.bearer import extract_bearer
from .security.jwt_validator import JwtValidator, check_token
from .security.origin import check_origin
from .security.rate_limit import TokenBucket, check_rate
from .security.scopes import check_scope, required_scope
from .security.stage import Decision
from .security.tls import check_transport
from .telemetry import gate_decisions, tracer

STAGE_ORDER = ("tls", "origin", "rate", "token", "scope", "tool")


@dataclass(frozen=True)
class RequestFacts:
    scheme: str
    host: str | None
    origin: str | None
    forwarded_proto: str | None
    authorization: str | None
    client_key: str


@dataclass
class HttpAdmission:
    decisions: list[Decision] = field(default_factory=list)
    claims: Claims | None = None
    token: str | None = None
    retry_after: int = 0

    @property
    def denial(self) -> Decision | None:
        return next((d for d in self.decisions if not d.allowed), None)


def _record(decision: Decision) -> None:
    gate_decisions.labels(
        stage=decision.stage,
        decision="allow" if decision.allowed else "deny",
        code=decision.code or "none",
    ).inc()


class Gate:
    def __init__(self, settings: Settings, validator: JwtValidator, bucket: TokenBucket):
        self.settings = settings
        self.validator = validator
        self.bucket = bucket

    def admit(self, facts: RequestFacts, require_https: bool | None = None) -> HttpAdmission:
        """Run the HTTP-level stages (tls, origin, rate, token). Stops at the first denial.

        require_https overrides the configured TLS requirement; the request-path trace uses it to show the
        hardened profile. Live traffic always uses the configured value.
        """
        result = HttpAdmission()
        settings = self.settings if require_https is None else replace(self.settings, require_https=require_https)
        with tracer.start_as_current_span("gate.http") as span:
            decision = check_transport(settings, facts.scheme, facts.forwarded_proto)
            if self._add(result, decision):
                return self._finish(result, span)
            decision = check_origin(self.settings, facts.host, facts.origin)
            if self._add(result, decision):
                return self._finish(result, span)
            decision, retry = check_rate(self.bucket, facts.client_key)
            result.retry_after = retry
            if self._add(result, decision):
                return self._finish(result, span)
            token, decision = extract_bearer(facts.authorization)
            if token is None:
                self._add(result, decision)
                return self._finish(result, span)
            decision, verified = check_token(self.validator, token)
            self._add(result, decision)
            if verified is not None:
                result.claims = verified.claims
                result.token = token
            return self._finish(result, span)

    def trace(self, facts: RequestFacts, tool: str, require_https: bool | None = None) -> HttpAdmission:
        """Admit, then evaluate scope and dispatch for one tool. Used by the request-path console."""
        result = self.admit(facts, require_https=require_https)
        if result.denial is not None or result.claims is None:
            return result
        with tracer.start_as_current_span("gate.scope") as span:
            span.set_attribute("mcp.tool", tool)
            decision = check_scope(result.claims.scopes, tool)
            if self._add(result, decision):
                return self._finish(result, span)
            self._add(result, Decision.allow("tool", f"{tool} may be dispatched"))
            return self._finish(result, span)

    @staticmethod
    def _add(result: HttpAdmission, decision: Decision) -> bool:
        result.decisions.append(decision)
        _record(decision)
        return not decision.allowed

    @staticmethod
    def _finish(result: HttpAdmission, span) -> HttpAdmission:
        span.set_attribute("gate.outcome", "deny" if result.denial else "allow")
        if result.denial is not None:
            span.set_attribute("gate.denied_at", result.denial.stage)
        return result


def scope_decision(claims: Claims, tool: str) -> Decision:
    """Scope stage for a tools/call. Recorded in metrics like every other gate decision."""
    decision = check_scope(claims.scopes, tool)
    _record(decision)
    return decision


def fill_skipped(decisions: list[Decision]) -> list[tuple[str, Decision | None]]:
    """Pair each pipeline stage with its decision, or None when a denial earlier in the path stopped it."""
    by_name = {d.stage: d for d in decisions}
    return [(name, by_name.get(name)) for name in STAGE_ORDER]


__all__ = [
    "Gate",
    "HttpAdmission",
    "RequestFacts",
    "STAGE_ORDER",
    "fill_skipped",
    "required_scope",
    "scope_decision",
]
