# Azure deployment (described, not verified)

`main.bicep` describes the hardened deployment: Container Apps for the UI (external HTTPS ingress) and the
API (internal ingress only), PostgreSQL Flexible Server, Log Analytics, and a user-assigned managed identity.

## Status

- Not run. Azure was not reachable from the build environment, and `az bicep build` was not available, so the
  template has not been compiled or deployed.
- Fixture mode is the only verified configuration. Compose was not run either (see docs/verification.md).

## Hardening it encodes

| Control | Setting |
| --- | --- |
| TLS | Ingress terminates HTTPS; `allowInsecure: false`; API sets `REQUIRE_HTTPS=true` and HSTS |
| Forwarded scheme | `TRUST_FORWARDED_PROTO=true`, which is safe only because the API is internal-only behind the UI |
| Host / Origin | `ALLOWED_HOSTS` lists the public host and the internal API name; `ALLOWED_ORIGINS` lists `https://<host>` |
| Tokens | `FIXTURE_ISSUER=false`; `JWT_JWKS_JSON` supplies the identity provider's public keys; `JWT_ISSUER` and `JWT_AUDIENCE` are fixed |
| Secrets | Database URL, JWKS and the downstream service credential are Container Apps secrets, passed as secure parameters |
| Identity | User-assigned managed identity attached to both apps |
| Scale | API `minReplicas: 1`, `maxReplicas` parameter. Rate limits are per replica (ADR 0003) |

## Deploy steps (once a subscription is available)

1. Build and push `backend/` and `frontend/` images to a registry.
2. `az group create -n <rg> -l <region>`
3. `az deployment group create -g <rg> -f deploy/azure/main.bicep -p publicHostname=<host> jwtIssuer=<issuer> apiImage=<image> uiImage=<image> postgresAdminPassword=@<file> jwksJson=@<file> downstreamServiceToken=@<file>`
4. Health: `GET https://<host>/health/ready`, then an unauthenticated `POST /mcp` must return 401 with a `WWW-Authenticate` challenge.

## Known gaps before production

- **Database networking.** Public access is disabled, but no VNet or private endpoint is defined. Add a VNet-injected environment and a private endpoint with private DNS.
- **Database credentials.** The admin password is a container secret. Move to Entra authentication for PostgreSQL, or Key Vault references with managed identity.
- **Front Door / WAF.** Not defined. Add Azure Front Door with WAF rules in front of the UI.
- **Issuer.** Point `jwtIssuer` and the JWKS at a real authorization server. Fixture keys must never reach this template.
- **Revocation and rate limits.** Revocation at the issuer is not implemented here, and rate limits are per replica.
