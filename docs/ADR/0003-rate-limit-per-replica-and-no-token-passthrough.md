# ADR 0003: Per-replica rate limiting and no token passthrough

## Status
Accepted, with a known limitation for rate limiting.

## Context
Two controls protect against abuse. A rate limit stops one client from exhausting the server. Passthrough, the
forwarding of a caller's token to a downstream service, lets a downstream trust a token it was never issued for
(the confused-deputy problem).

## Decision
- Rate limiting is a token bucket per client address (`app/security/rate_limit.py`). It runs before token
  validation, so unauthenticated floods are cut early. Excess requests get HTTP 429 and `Retry-After`.
- The state lives in process memory. Limits are per replica. With N replicas the effective ceiling is up to N
  times the configured rate. A shared limiter (for example Redis or the gateway) is the production fix.
- The server never forwards the inbound token. Downstream calls carry the service credential and an
  `X-Verified-Subject` header (`app/security/passthrough.py`). The guard refuses any outbound header that
  contains the inbound token.

## Consequences
- Rate limits are an approximation across replicas. The documented limit is "per replica".
- Downstream systems must trust the service credential and the subject header. That trust is a deployment
  decision, and the fixture ticket system checks the service credential on every call.
