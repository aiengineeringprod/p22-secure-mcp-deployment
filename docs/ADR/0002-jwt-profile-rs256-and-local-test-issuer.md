# ADR 0002: JWT profile (RS256 only) and a local test issuer for fixture mode

## Status
Accepted.

## Context
The server must validate OAuth 2.0 bearer tokens without a live identity provider, because Azure was not
reachable when this project was built. Tests still need valid, expired, wrong-audience, wrong-issuer and forged
tokens.

## Decision
- Validate JWTs with PyJWT. The algorithm list is `["RS256"]` and the header `alg` is checked before any key is
  selected, which refuses `none` and HS256 confusion.
- Require `sub, iss, aud, exp, iat, tenant_id, scope`. Check issuer and audience exactly. Accept leeway of 30
  seconds by default.
- Keys come from a JWKS. In fixture mode, `app/security/issuer.py` generates an RSA key in memory at process
  start and publishes its JWKS. A second, unpublished key forges signatures for tests. Nothing is written to disk.
- Fixture token routes (`/api/v1/fixtures/tokens`, `/api/v1/gate/trace`) return 404 unless `FIXTURE_ISSUER=true`.

## Consequences
- Fixture tokens are not secrets and must never be accepted in production. Azure sets `FIXTURE_ISSUER=false`.
- Revocation is not implemented. Short token lifetimes and narrow scopes limit exposure; see the threat model.
- Opaque tokens and token introspection are not supported. Adding them is a separate decision.
