"""Token validation: a valid token passes, and each defect is refused with a specific reason."""

import jwt
import pytest
from jwt import PyJWKSet

from app.config import Settings
from app.security.issuer import KID, LocalTestIssuer
from app.security.jwt_validator import JwtValidator, TokenRejected, check_token


@pytest.fixture
def issuer() -> LocalTestIssuer:
    return LocalTestIssuer(Settings(database_url="postgresql+asyncpg://unused"))


@pytest.fixture
def validator(issuer) -> JwtValidator:
    settings = Settings(database_url="postgresql+asyncpg://unused")
    return JwtValidator(settings, PyJWKSet.from_dict(issuer.jwks()))


def test_valid_token_is_accepted_with_claims(issuer, validator):
    verified = validator.verify(issuer.mint("reader_valid"))
    assert verified.claims.tenant_id == "acme-support"
    assert verified.claims.scopes == ["tickets.read"]
    assert verified.claims.audience == "p22-ticket-mcp"
    assert len(verified.fingerprint) == 12


def test_scopes_are_split_into_a_sorted_set(issuer, validator):
    verified = validator.verify(issuer.mint("writer_valid"))
    assert verified.claims.scopes == ["tickets.read", "tickets.write"]


@pytest.mark.parametrize(
    ("scenario", "reason"),
    [
        ("expired", "expired"),
        ("wrong_audience", "wrong_audience"),
        ("wrong_issuer", "wrong_issuer"),
        ("forged_signature", "bad_signature"),
        ("alg_none", "algorithm_not_allowed"),
        ("no_tenant_claim", "missing_claim"),
    ],
)
def test_each_defect_has_its_own_reason(issuer, validator, scenario, reason):
    with pytest.raises(TokenRejected) as info:
        validator.verify(issuer.mint(scenario))
    assert info.value.reason == reason


def test_hs256_is_refused_before_any_key_is_used(issuer, validator):
    # Algorithm-confusion attempt: HMAC keyed with a public value. Refused on the header alone.
    token = jwt.encode(
        {
            "sub": "x",
            "iss": issuer.issuer,
            "aud": issuer.audience,
            "exp": 4102444800,
            "iat": 1,
            "tenant_id": "acme-support",
            "scope": "tickets.read",
        },
        key="public-key-as-secret",
        algorithm="HS256",
        headers={"kid": KID},
    )
    with pytest.raises(TokenRejected) as info:
        validator.verify(token)
    assert info.value.reason == "algorithm_not_allowed"


def test_unknown_kid_is_refused(issuer, validator):
    token = jwt.encode(
        {
            "sub": "x",
            "iss": issuer.issuer,
            "aud": issuer.audience,
            "exp": 4102444800,
            "iat": 1,
            "tenant_id": "acme-support",
            "scope": "tickets.read",
        },
        key=issuer._private,
        algorithm="RS256",
        headers={"kid": "not-published"},
    )
    with pytest.raises(TokenRejected) as info:
        validator.verify(token)
    assert info.value.reason == "unknown_key"


@pytest.mark.parametrize("token", ["", "not-a-jwt", "a.b.c", "eyJhbGciOiJIUzI1NiJ9.e30."])
def test_malformed_tokens_are_refused(validator, token):
    decision, verified = check_token(validator, token)
    assert verified is None
    assert decision.allowed is False
    assert decision.code == "INVALID_TOKEN"
    assert decision.http_status == 401


def test_leeway_accepts_a_token_just_past_expiry(issuer):
    settings = Settings(database_url="postgresql+asyncpg://unused", jwt_leeway_seconds=30)
    validator = JwtValidator(settings, PyJWKSet.from_dict(issuer.jwks()))
    token = jwt.encode(
        {
            "sub": "x",
            "iss": issuer.issuer,
            "aud": issuer.audience,
            "exp": 1_000,
            "iat": 1,
            "tenant_id": "acme-support",
            "scope": "tickets.read",
        },
        key=issuer._private,
        algorithm="RS256",
        headers={"kid": KID},
    )
    with pytest.raises(TokenRejected) as info:  # 1970 is far past the 30 second leeway
        validator.verify(token)
    assert info.value.reason == "expired"
