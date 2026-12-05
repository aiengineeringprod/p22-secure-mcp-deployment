# P22 | Secure MCP Deployment

A remote MCP server hardened the way a production service should be: OAuth 2.0 bearer tokens validated for
issuer, audience, expiry and signature; one scope per tool; Origin and Host checks against DNS rebinding;
per-client rate limits; no token passthrough; and an audit trail. A console animates each request through the
controls and shows where it was allowed or denied.

## Run with Docker Compose (primary path)

```bash
cp .env.example .env                       # then set POSTGRES_PASSWORD (for example: openssl rand -hex 24)
docker compose up --build -d
curl -s http://127.0.0.1:8222/health/ready  # {"status":"ready"} once the database is up
```

- UI: http://127.0.0.1:5222 (open **Request Path** first)
- API and Swagger UI: http://127.0.0.1:8222/docs
- Traces (Jaeger): http://127.0.0.1:16722

> **Status:** Docker Compose was **not run** while this project was built, because the Docker engine did not
> respond. The compose file was checked only for YAML structure. The native path below was run and verified.
> See [docs/verification.md](docs/verification.md).

Run the test profile with `docker compose --profile test run --rm tests` (backend) and
`docker compose --profile test run --rm ui-tests` (frontend unit tests).

## Screenshots

| | |
|---|---|
| ![Request path, allowed](docs/screenshots/request-path-allow.png) | ![Request path, denied at scope](docs/screenshots/request-path-deny-scope.png) |
| Request path, default scenario | Reader tries to close a ticket, denied at scope |
| ![Request path, denied at origin](docs/screenshots/request-path-deny-origin.png) | ![Tool console](docs/screenshots/tool-console.png) |
| Cross-site browser request, denied at origin | Tool console: JSON-RPC over the protected endpoint |
| ![Tickets and audit](docs/screenshots/tickets-audit.png) | ![Controls](docs/screenshots/controls.png) |
| Tenant tickets and the hashed audit trail | Controls inventory and error taxonomy |
| ![About](docs/screenshots/about-project.png) | ![Code explained](docs/screenshots/code-explained.png) |
| Knowledge Base: About this Project | Knowledge Base: Code Explained |
| ![API explorer](docs/screenshots/api-explorer.png) | ![Check my understanding](docs/screenshots/check-my-understanding.png) |
| API Explorer (live OpenAPI) | Check My Understanding |
| ![Mobile request path](docs/screenshots/mobile-request-path.png) | |
| Phone width (390 px) | |

## What it does

Each protected request crosses six stages in order and stops at the first denial:

`TLS -> origin -> rate -> token -> scope -> tool`

| Tool | Scope | Notes |
|---|---|---|
| `search_tickets` | `tickets.read` | Read. Tenant comes from the token. |
| `get_ticket` | `tickets.read` | Read. Bounded retries under one deadline. |
| `close_ticket` | `tickets.write` | Side effect. Idempotency key. A lost acknowledgement is `unknown_remote_outcome` and is never retried. |

Fixture identities (minted in the console, signed by a local test issuer):

| Scenario | Expected |
|---|---|
| `reader_valid`, `writer_valid`, `other_tenant_writer`, `ops_valid` | Allowed for their scopes |
| `forged_signature`, `wrong_audience`, `wrong_issuer`, `expired`, `alg_none`, `no_tenant_claim` | Refused at token |

## Architecture

See [docs/architecture.md](docs/architecture.md) for the component diagram, trust boundaries and the STRIDE
threat model. Decisions are in [docs/ADR](docs/ADR). The Azure description is in
[deploy/azure/main.bicep](deploy/azure/main.bicep).

Layout:

```text
backend/app/security/   one file per control (tls, origin, rate_limit, bearer, jwt_validator, issuer, scopes,
                        passthrough, redaction, audit, stage)
backend/app/gate.py     orders the controls; used by /mcp, REST and the request-path trace
backend/app/mcp/        official mcp SDK server, transport, tools/ (one file per tool)
backend/app/downstream/ ticket system adapter and resilience (deadlines, bounded retries, unknown outcome)
backend/tests/          unit/, integration/, adversarial/
frontend/src/           React console, Knowledge Base, quiz, request-path animation
frontend/e2e/           Playwright end-to-end tests
api/openapi.json        exported from the running app
deploy/                 init.sql and the Azure Bicep description
```

## Run without Docker (verified path)

Requires Python 3.11+, Node 22+ and PostgreSQL 16 or 17.

```bash
createdb -h 127.0.0.1 -p 5432 p22
cd backend && python3 -m venv .venv && .venv/bin/pip install -e '.[test]'
DATABASE_URL=postgresql+asyncpg://$USER@127.0.0.1:5432/p22 \
ALLOWED_HOSTS=localhost:8222,127.0.0.1:8222,127.0.0.1:5222,localhost:5222 \
ALLOWED_ORIGINS=http://127.0.0.1:5222,http://localhost:5222 \
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8222

cd ../frontend && npm ci && npm run build
node node_modules/vite/bin/vite.js preview --host 127.0.0.1 --port 5222 --strictPort
```

Then open http://127.0.0.1:5222. The preview proxies `/api`, `/mcp` and `/.well-known` to the API on 8222.

## Tests

```bash
# Backend: unit tests run without a database. The DB-backed tests need TEST_DATABASE_URL (name must contain p22_test).
cd backend
TEST_DATABASE_URL=postgresql+asyncpg://$USER@127.0.0.1:5432/p22_test .venv/bin/python -m pytest -q

# Frontend
cd frontend
npm run typecheck
npm test                       # Vitest; run from a path without a colon (see troubleshooting)
npm run build
node node_modules/@playwright/test/cli.js test   # Playwright e2e against P22_BASE_URL (default 5222)
node scripts/screenshots.mjs   # refresh docs/screenshots

# Export the live spec
curl -s http://127.0.0.1:8222/openapi.json > api/openapi.json
```

Latest results are in [docs/verification.md](docs/verification.md).

## Security configuration

| Variable | Local default | Azure |
|---|---|---|
| `FIXTURE_ISSUER` | `true` (local test issuer) | `false` |
| `JWT_JWKS_JSON` | empty (fixture keys used) | identity provider JWKS |
| `JWT_ISSUER` / `JWT_AUDIENCE` | `http://local-issuer.p22.test` / `p22-ticket-mcp` | real issuer / resource |
| `REQUIRE_HTTPS` | `false` (the trace uses the hardened profile) | `true` |
| `TRUST_FORWARDED_PROTO` | `true` behind nginx | `true` behind the ingress only |
| `ALLOWED_HOSTS` / `ALLOWED_ORIGINS` | local hosts | public host |
| `RATE_LIMIT_PER_MINUTE` | `120` per client, per replica | same |
| `DOWNSTREAM_DEADLINE_MS` / `DOWNSTREAM_READ_RETRIES` | `500` / `2` | same |
| `DOWNSTREAM_SERVICE_TOKEN` | fixture value, labelled not a secret | secret store |

Secrets: `.env` is local and git-ignored. Only `.env.example` is committed. No real credentials are in the
repository. Tokens minted by the fixture issuer are not secrets and are never accepted when `FIXTURE_ISSUER` is off.

## Troubleshooting

- **401 `INVALID_TOKEN`, "signature"**: the token came from a different process. Fixture keys are per process,
  so mint a new token after a restart.
- **403 `HOST_NOT_ALLOWED`**: the Host header is not in `ALLOWED_HOSTS`. Add it, or call through the UI.
- **403 `ORIGIN_NOT_ALLOWED`**: the browser origin is not in `ALLOWED_ORIGINS`.
- **429 `RATE_LIMITED`**: wait for `Retry-After`. Limits are per replica.
- **`/health/ready` is 503**: the database is not reachable at `DATABASE_URL`.
- **Vitest or jsdom errors on a path with a colon**: this repository path contains `:`. Run `npm test` from a
  copy without it (`rsync -a --exclude node_modules ./ /path/without/colon/` and `npm ci` there).
- **Docker engine not responding**: `timeout 15 docker info` first. This project was built with Docker unresponsive.

## Known limitations and deferred production controls

- No live identity provider. All tokens come from the local fixture issuer; the JWKS path is implemented but only
  the fixture key set was exercised.
- No token revocation or introspection. Short lifetimes and narrow scopes are the mitigation.
- Rate limits are per replica (ADR 0003).
- PostgreSQL uses an admin password as a secret. Entra authentication is deferred.
- The Azure template is not validated or deployed. It has a known database networking gap (no VNet or private
  endpoint yet). See [deploy/azure/README.md](deploy/azure/README.md).
- MCP resources and prompts are not implemented. The server exposes tools only.
- Load tests, latency percentiles, and a versioned regression evaluation dataset are not included. No benchmark
  claims are made.
- Jaeger span export is configured, but spans were not inspected.
- Idempotency for two simultaneous first requests with the same key is not serialised with an advisory lock.

<!-- COMPOSE_CI:START -->
## Portable Compose CI

The [Compose CI workflow](.github/workflows/compose-ci.yml) runs on pull requests,
pushes to `main`/`master`, and manual dispatch. It builds images, executes backend
and frontend tests, starts a fresh fixture stack, and checks readiness, OpenAPI
and Swagger through the UI proxy.
Browser scenarios are not part of this project's baseline CI gate.

Run the same checks from this project directory:

```bash
python3 .github/scripts/compose_ci.py --project-id p22
```

CI generates temporary credentials from `.env.example`; it does not read or
overwrite your `.env`. It removes only its own temporary Compose stack and volumes.
Safe summaries, redacted logs and available browser screenshots are written to
`ci-artifacts/` (git-ignored). No Azure credentials or paid model calls are required.

Workflow presence/configuration validation is not a hosted CI success claim,
live Azure verification or production certification.
<!-- COMPOSE_CI:END -->
