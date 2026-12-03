"""Local test issuer for fixture mode. It signs RS256 tokens with an in-memory key and publishes the JWKS.

This exists so the gate can run offline and so tests can mint valid, expired, wrong-audience and forged
tokens. It is never used when FIXTURE_ISSUER is false. Keys are generated per process and never written
to disk. Azure deployments validate against a real identity provider's JWKS instead.
"""

from datetime import UTC, datetime, timedelta

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from ..config import Settings

KID = "p22-local-test-1"
SCENARIOS = {
    "reader_valid": {"scope": "tickets.read", "tenant_id": "acme-support"},
    "writer_valid": {"scope": "tickets.read tickets.write", "tenant_id": "acme-support"},
    "other_tenant_writer": {"scope": "tickets.read tickets.write", "tenant_id": "other-tenant"},
    "ops_valid": {"scope": "ops.read", "tenant_id": "acme-support"},
    "expired": {"scope": "tickets.read tickets.write", "tenant_id": "acme-support", "expired": True},
    "wrong_audience": {"scope": "tickets.read", "tenant_id": "acme-support", "audience": "some-other-api"},
    "wrong_issuer": {"scope": "tickets.read", "tenant_id": "acme-support", "issuer": "https://evil.example"},
    "forged_signature": {"scope": "tickets.read tickets.write", "tenant_id": "acme-support", "forged": True},
    "alg_none": {"scope": "tickets.read tickets.write", "tenant_id": "acme-support", "alg_none": True},
    "no_tenant_claim": {"scope": "tickets.read", "tenant_id": None},
}


class LocalTestIssuer:
    def __init__(self, settings: Settings):
        self.issuer = settings.jwt_issuer
        self.audience = settings.jwt_audience
        self._private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        # A second key that is never published: used to forge signatures in adversarial tests.
        self._rogue = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def jwks(self) -> dict:
        public = jwt.algorithms.RSAAlgorithm.to_jwk(self._private.public_key(), as_dict=True)
        public.update({"kid": KID, "use": "sig", "alg": "RS256"})
        return {"keys": [public]}

    def mint(self, scenario: str, subject: str = "svc-analyst-01") -> str:
        if scenario not in SCENARIOS:
            raise KeyError(scenario)
        spec = SCENARIOS[scenario]
        now = datetime.now(UTC)
        exp = now - timedelta(minutes=5) if spec.get("expired") else now + timedelta(minutes=10)
        payload = {
            "sub": subject,
            "iss": spec.get("issuer", self.issuer),
            "aud": spec.get("audience", self.audience),
            "iat": int(now.timestamp()),
            "exp": int(exp.timestamp()),
            "scope": spec["scope"],
        }
        if spec.get("tenant_id") is not None:
            payload["tenant_id"] = spec["tenant_id"]
        headers = {"kid": KID, "alg": "RS256"}
        if spec.get("alg_none"):
            return jwt.encode(payload, key=None, algorithm="none", headers={"kid": KID})
        key = self._rogue if spec.get("forged") else self._private
        return jwt.encode(payload, key=key, algorithm="RS256", headers=headers)
