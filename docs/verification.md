# Verification

## Current fixture container release (2026-12-06)

[Source-matched report](../../../quality/ci-checks/p22-browser-release/results.json):
**142 backend / 16 frontend / 6 browser tests passed, zero skipped**.
Compose configuration, runtime/test image builds, readiness, OpenAPI/Swagger,
browser scenarios and cleanup passed. Eleven fresh README-linked screenshots
are persisted in `docs/screenshots/`.

CI requires the fixture OAuth issuer instead of inventing an API-key identity.
Compose now explicitly allows the loopback UI hosts used by the request-path
scenarios; the negative Origin/Host controls remain enabled. Browser checks cover
allowed requests, scope denial, tenant tickets, menu order and seven-answer grading.
The existing screenshot harness is a required suite hook: it verifies Origin
denial, a successful protected MCP call, live source and at most 1px mobile overflow.
The reader screenshot explicitly shows that audit requires `ops.read`.

Initial failed-attempt reports and logs remain alongside the current report:
the API-key assumption blocked browser execution, then the missing loopback
scenario Host caused unexpected denials. Every owned stack and volume was removed.

Repeat from this project:

```bash
python3 .github/scripts/compose_ci.py --project-id p22 --browser
```

This is an isolated working-tree fixture run, not hosted Actions, clean-checkout
reproduction, a live identity-provider/TLS deployment, Azure or independent
security acceptance. Existing databases were untouched.

## Historical native verification

## Environment and what was run

| Item | Result |
| --- | --- |
| Backend tests | **142 passed, 0 failed** (71 unit, 71 DB-backed integration and adversarial). Python 3.14 venv, native PostgreSQL 17 on 127.0.0.1:55446 (database `p22_test`). |
| Lint | `ruff check app tests`: all checks passed. |
| Frontend typecheck and build | `tsc --noEmit` clean; `vite build` passed. |
| Frontend unit tests | Vitest: **16 passed, 0 failed** (4 files). Run from a colon-free mirror copy in the scratchpad, because the workspace path contains a colon, which breaks Vitest's jsdom suites. |
| End-to-end | Playwright (Chromium, `node` runner): **6 passed, 0 failed** against the native API (8222) and UI preview (5222). |
| Screenshots | **11 captured** into `docs/screenshots/` with `node scripts/screenshots.mjs`. |
| OpenAPI | Exported from the running app to `api/openapi.json` (14 operations). |
| Docker Compose | **Not run.** `timeout 15 docker info` did not respond (exit 1). Docker was not restarted. `compose.yaml` parses as YAML and lists the expected services; that is all. |
| Azure | **Not verified.** `main.bicep` was not compiled (`az bicep build` unavailable) and not deployed. |

## Acceptance criteria (PRD section 12) to tests

| Criterion | Evidence | Status |
| --- | --- | --- |
| Setup and execution work from a clean checkout using documented commands | README native steps were followed in this build. Compose path was not run. | Partly verified: native only |
| API contracts and configuration are versioned | `POLICY_VERSION`, `CONTRACT_VERSION`, `api/openapi.json`, `test_every_operation_has_a_summary_and_tag` (`tests/integration/test_api.py`) | Verified |
| At least 10 positive, negative and boundary test cases | `tests/unit/test_scopes_and_registry.py` (boundary and negative input parametrisations), `tests/unit/test_controls_transport_origin.py`, `tests/integration/test_api.py::test_ticket_list_limit_boundaries` | Verified (60+ cases) |
| Authorization and tenant isolation tests pass | `tests/adversarial/test_tenant_isolation.py`, `test_missing_scope.py`, `tests/integration/test_api.py::test_ticket_list_is_tenant_scoped` | Verified |
| Timeout, retry and unknown-outcome behaviour is demonstrated | `tests/integration/test_mcp_flow.py::test_slow_read_exhausts_bounded_retries_and_reports_a_timeout`, `test_lost_acknowledgement_is_unknown_outcome_and_is_not_retried`; `tests/unit/test_resilience.py` | Verified |
| Traces and operational metrics are queryable | `/metrics` with `ops.read`: `tests/adversarial/test_missing_scope.py::test_metrics_need_ops_read`. Traces are exported to Jaeger when configured; not inspected here. | Metrics verified; traces not verified |
| README includes architecture, local run, test, security and troubleshooting | `README.md` | Verified by inspection |
| Known limitations and deferred production controls documented | `README.md` (deferred list), `deploy/azure/README.md`, `docs/architecture.md` | Verified by inspection |

## Security controls to tests

| Control (file) | Tests |
| --- | --- |
| TLS (`app/security/tls.py`) | `test_controls_transport_origin.py` (6 cases), `test_cross_origin_and_transport.py::test_plaintext_is_refused_and_https_is_accepted_when_tls_is_required`, `test_forwarded_proto_is_ignored_when_the_proxy_is_not_trusted` |
| Origin and Host (`app/security/origin.py`) | `test_controls_transport_origin.py`, `test_cross_origin_and_transport.py` (cross-origin, DNS rebinding, audit) |
| Rate limit (`app/security/rate_limit.py`) | `test_controls_transport_origin.py` (bucket capacity, refill, isolation), `test_mcp_flow.py::test_rate_limit_refuses_with_retry_after` |
| Bearer extraction (`app/security/bearer.py`) | `test_bearer_redaction_passthrough.py`, `test_forged_and_malformed_tokens.py::test_token_in_the_query_string_is_never_read` |
| JWT validation (`app/security/jwt_validator.py`) | `test_jwt_validator.py` (valid, expired, audience, issuer, forged, alg none, HS256, unknown kid, malformed, leeway), `test_forged_and_malformed_tokens.py`, `test_wrong_audience_and_issuer.py` |
| Scopes (`app/security/scopes.py`) | `test_scopes_and_registry.py`, `test_missing_scope.py`, `test_gate_pipeline.py` |
| No passthrough (`app/security/passthrough.py`) | `test_passthrough_and_injection.py` (service credential only; guard raises on inbound token; downstream rejects a wrong credential) |
| Redaction (`app/security/redaction.py`) | `test_bearer_redaction_passthrough.py` |
| Audit identity (`app/security/audit.py`) | `test_mcp_flow.py::test_every_tool_call_is_audited_with_a_hashed_subject`, `test_api.py::test_audit_needs_ops_read_and_is_hash_only` |
| Ticket text as data | `test_mcp_flow.py::test_search_returns_injected_ticket_text_as_data_and_changes_nothing`, `test_passthrough_and_injection.py` |
| Request path order | `test_gate_pipeline.py`, `test_api.py` trace tests, `vitest logic.test.ts` |
| MCP SDK interop | `test_mcp_sdk_client.py` (official client over real HTTP, with and without a token) |

## Frontend checks

- `Quiz.test.tsx`: 4 tracks, 7 questions each, grading, reset, track switch.
- `logic.test.ts`: request-path order, animation stop point, headlines, scenario table.
- `jsonrpc.test.ts`: gate refusal vs tool error vs success classification.
- `e2e/project.spec.ts`: animated denial, allowed path, nav order, quiz grading, token minting and ticket list, API explorer.

## Not verified or not done

- Docker Compose (engine unresponsive). Native verification only.
- Azure: no live calls, no deployment, Bicep not compiled.
- Real identity provider: all tokens come from the local fixture issuer.
- Load test and latency percentiles (p50/p95/p99), throughput, and a versioned regression dataset: not measured.
- Trace inspection in Jaeger.
- Concurrency race between two first requests with the same idempotency key: the update only transitions open
  tickets, so the second gets a conflict, but no advisory lock is taken.
