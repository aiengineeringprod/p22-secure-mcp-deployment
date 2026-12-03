# Architecture and threat model

## Components

```mermaid
flowchart LR
  Client["MCP client or browser"] -->|HTTPS| Edge["UI / nginx (5222)"]
  Edge -->|"/api, /mcp (internal)"| API["FastAPI + MCP SDK (8222)"]
  API --> Gate{{"Gate: TLS, origin, rate, token, scope"}}
  Gate --> Tool["Tool (one file each)"]
  Tool --> Down["Ticket system adapter (service credential)"]
  Down --> DB[("PostgreSQL: tickets, idempotency, audit")]
  API --> Obs["Prometheus metrics, OpenTelemetry spans"]
```

## Request path

`app/gate.py` runs the stages in order and stops at the first denial:

| Stage | Control | File | Denial |
| --- | --- | --- | --- |
| tls | HTTPS required when configured; HSTS | `security/tls.py` | 403 `TRANSPORT_INSECURE` |
| origin | Host allowlist (DNS rebinding), Origin allowlist | `security/origin.py` | 403 `HOST_NOT_ALLOWED`, `ORIGIN_NOT_ALLOWED` |
| rate | Token bucket per client | `security/rate_limit.py` | 429 `RATE_LIMITED` |
| token | Bearer extraction and JWT validation | `security/bearer.py`, `security/jwt_validator.py` | 401 `UNAUTHENTICATED`, `INVALID_TOKEN` |
| scope | One scope per tool, deny by default | `security/scopes.py` | 403 `INSUFFICIENT_SCOPE` (tool result `authorization`) |
| tool | Tenant-scoped execution, deadlines, idempotency, audit | `mcp/tools/*.py`, `downstream/*.py` | taxonomy codes |

The MCP endpoint runs the first four stages in the route and the scope stage in `tools/call`. The request-path
console calls `POST /api/v1/gate/trace`, which runs the same `Gate` code, so the animation shows the real
decision.

## Trust boundaries

1. Internet to ingress: TLS, untrusted client.
2. Ingress to API: `X-Forwarded-Proto` is trusted only from this hop.
3. Caller to tool: the token is the only identity. Tenant and scopes come from the verified claims.
4. API to downstream: the service credential only. The inbound token is never forwarded.
5. Tool content: ticket text is untrusted data. It is returned to the caller and never changes policy.

## Threat model (STRIDE)

| Threat | Example | Control | Test |
| --- | --- | --- | --- |
| Spoofing | Forged JWT signature | RS256 with published JWKS only | `test_forged_and_malformed_tokens.py` |
| Spoofing | `alg: none` or HS256 confusion | Algorithm allowlist before key lookup | `test_jwt_validator.py`, `test_forged_and_malformed_tokens.py` |
| Spoofing | Token for another API | Audience must contain this resource | `test_wrong_audience_and_issuer.py` |
| Spoofing | DNS rebinding | Host allowlist | `test_cross_origin_and_transport.py` |
| Tampering | Injected instruction in ticket text | Data-only handling; scope check ignores text | `test_passthrough_and_injection.py` |
| Repudiation | Denied call with no record | Denials audited with stage and code | `test_missing_scope.py`, `test_cross_origin_and_transport.py` |
| Information disclosure | Token forwarded downstream | Passthrough guard; service credential only | `test_passthrough_and_injection.py` |
| Information disclosure | Cross-tenant read | Tenant from token; not-found for foreign rows | `test_tenant_isolation.py` |
| Information disclosure | Token in logs or URLs | Header-only bearer; redaction | `test_bearer_redaction_passthrough.py` |
| Denial of service | Request flood | Per-client token bucket | `test_controls_transport_origin.py`, `test_mcp_flow.py` |
| Elevation of privilege | Reader closes a ticket | One scope per tool | `test_missing_scope.py`, `test_gate_pipeline.py` |
| Elevation of privilege | Tenant chosen by tool argument | Input models forbid extra fields | `test_scopes_and_registry.py` |

## Residual risks and human intervention

- **Stolen valid token.** Usable until expiry. Mitigation: short lifetimes, narrow scopes, issuer revocation
  (not implemented). Operators revoke at the issuer and rotate the downstream credential.
- **Per-replica rate limits.** See ADR 0003. Operators size limits for the replica count or add a shared limiter.
- **Downstream trusts the service credential.** A leaked credential allows any tenant action permitted to the
  service. Mitigation: store in a secret store, rotate, and scope the downstream account.
- **Unknown remote outcome.** A lost acknowledgement on a write needs a human or a reconciliation job that reads
  the ticket and decides. The server never retries it.
- **Fixture issuer.** Acceptable only offline. Azure configuration must set `FIXTURE_ISSUER=false`.

## Observability

- Metrics (`/metrics`, requires `ops.read`): `p22_gate_decisions{stage,decision,code}`, `p22_tool_calls`,
  `p22_downstream_retries`, `p22_tool_duration_seconds`. Labels carry no tokens, subjects or ticket text.
- Audit (`/api/v1/audit`, requires `ops.read`): tenant, hashed subject, request id, tool, stage, decision, code,
  policy version, timestamp.
- Traces: one span for the HTTP gate, one per tool call. Exported to Jaeger when `OTEL_EXPORTER_OTLP_ENDPOINT`
  is set. Span export was configured but not inspected in this build.

## Standards alignment (named, not certified)

- OWASP LLM Top 10: LLM01 prompt injection (ticket text as data), LLM06 excessive agency (scope gating),
  LLM08 vector/context control (none in this slice).
- NIST AI RMF: Govern and Map through the threat model above; Measure through the test map in verification.md.
- RFC 6750 (bearer), RFC 9068 (JWT access token profile, partial), RFC 9728 (protected resource metadata).
