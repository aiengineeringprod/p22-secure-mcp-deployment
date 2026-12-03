"""OAuth 2.0 access-token validation for JWTs (RFC 9068 profile, simplified).

Checks, in order: header algorithm is RS256 (none and HS256 are refused before any key is used), kid is
known, signature, issuer equals the configured issuer, audience contains this MCP resource, exp/iat/nbf
within leeway, and the tenant_id and scope claims are present. Any failure is a 401 with a reason code.
"""

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime

import jwt
from jwt import PyJWKSet

from ..config import Settings
from ..contracts import Claims
from .stage import Decision

ALLOWED_ALGORITHMS = ("RS256",)
REQUIRED_CLAIMS = ("sub", "iss", "aud", "exp", "iat", "tenant_id", "scope")


class TokenRejected(Exception):
    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


@dataclass(frozen=True)
class VerifiedToken:
    claims: Claims
    fingerprint: str


class JwtValidator:
    def __init__(self, settings: Settings, jwks: PyJWKSet | None):
        self.issuer = settings.jwt_issuer
        self.audience = settings.jwt_audience
        self.leeway = settings.jwt_leeway_seconds
        self.jwks = jwks

    def verify(self, token: str) -> VerifiedToken:
        if self.jwks is None:
            raise TokenRejected("no_keys_configured")
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as exc:
            raise TokenRejected("malformed") from exc
        algorithm = header.get("alg")
        if algorithm not in ALLOWED_ALGORITHMS:
            # none, HS256 and anything else are refused before a key is selected.
            raise TokenRejected("algorithm_not_allowed")
        kid = header.get("kid")
        try:
            key = self.jwks[kid].key
        except (KeyError, TypeError) as exc:
            raise TokenRejected("unknown_key") from exc
        try:
            payload = jwt.decode(
                token,
                key=key,
                algorithms=list(ALLOWED_ALGORITHMS),
                audience=self.audience,
                issuer=self.issuer,
                leeway=self.leeway,
                options={"require": list(REQUIRED_CLAIMS)},
            )
        except jwt.ExpiredSignatureError as exc:
            raise TokenRejected("expired") from exc
        except jwt.InvalidAudienceError as exc:
            raise TokenRejected("wrong_audience") from exc
        except jwt.InvalidIssuerError as exc:
            raise TokenRejected("wrong_issuer") from exc
        except jwt.InvalidSignatureError as exc:
            raise TokenRejected("bad_signature") from exc
        except jwt.MissingRequiredClaimError as exc:
            raise TokenRejected("missing_claim") from exc
        except jwt.PyJWTError as exc:
            raise TokenRejected("invalid") from exc
        scope = payload.get("scope")
        tenant = payload.get("tenant_id")
        if not isinstance(scope, str) or not isinstance(tenant, str) or not tenant:
            raise TokenRejected("missing_claim")
        audiences = payload["aud"] if isinstance(payload["aud"], list) else [payload["aud"]]
        claims = Claims(
            subject=str(payload["sub"]),
            tenant_id=tenant,
            scopes=sorted(set(scope.split())),
            issuer=str(payload["iss"]),
            audience=self.audience if self.audience in audiences else str(audiences[0]),
            expires_at=datetime.fromtimestamp(int(payload["exp"]), tz=UTC),
        )
        fingerprint = hashlib.sha256(token.encode()).hexdigest()[:12]
        return VerifiedToken(claims=claims, fingerprint=fingerprint)


def check_token(validator: JwtValidator, token: str) -> tuple[Decision, VerifiedToken | None]:
    try:
        verified = validator.verify(token)
    except TokenRejected as rejected:
        return Decision.deny(
            "token", "INVALID_TOKEN", 401, f"Token rejected: {rejected.reason.replace('_', ' ')}"
        ), None
    return Decision.allow("token", f"Token verified for tenant {verified.claims.tenant_id}"), verified
