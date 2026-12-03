# ADR 0001: Stateless streamable HTTP on the official MCP SDK

## Status
Accepted.

## Context
A remote MCP server must be reachable through a load balancer and run as several replicas. The MCP streamable
HTTP transport can hold a session in memory, which pins a client to one replica.

## Decision
- Use the official `mcp` Python SDK low-level `Server` with `StreamableHTTPSessionManager(stateless=True,
  json_response=True)`. Each POST is independent; no session header is needed.
- Put the security gate in front of the SDK. The FastAPI route runs TLS, origin, rate and token checks before
  the request reaches the SDK. Scope is checked inside `tools/call`, because it depends on the tool.
- Keep one tool per file and one scope per tool in `app/security/scopes.py`.

## Consequences
- Any replica serves any request. Rate limit state is per replica (see ADR 0003).
- Server-initiated messages and SSE streams are not offered. GET returns 405 in this mode.
- The SDK does not enforce OAuth, so the gate is this project's responsibility and is covered by tests in
  `tests/adversarial/`.
