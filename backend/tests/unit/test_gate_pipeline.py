"""The request path order (tls -> origin -> rate -> token -> scope -> tool) and first-denial stop."""

from jwt import PyJWKSet

from app.config import Settings
from app.gate import STAGE_ORDER, Gate, RequestFacts, fill_skipped
from app.security.issuer import LocalTestIssuer
from app.security.jwt_validator import JwtValidator
from app.security.rate_limit import TokenBucket

ORIGIN = "http://127.0.0.1:5222"


def make_gate(**kw) -> tuple[Gate, LocalTestIssuer]:
    settings = Settings(database_url="x", allowed_hosts=("127.0.0.1:5222",), allowed_origins=(ORIGIN,), **kw)
    issuer = LocalTestIssuer(settings)
    validator = JwtValidator(settings, PyJWKSet.from_dict(issuer.jwks()))
    return Gate(settings, validator, TokenBucket(per_minute=1000)), issuer


def facts(token: str | None, **kw) -> RequestFacts:
    base = {
        "scheme": "https",
        "host": "127.0.0.1:5222",
        "origin": ORIGIN,
        "forwarded_proto": None,
        "authorization": f"Bearer {token}" if token else None,
        "client_key": "t",
    }
    base.update(kw)
    return RequestFacts(**base)


def test_stage_order_is_the_documented_path():
    assert STAGE_ORDER == ("tls", "origin", "rate", "token", "scope", "tool")


def test_valid_reader_may_dispatch_search():
    gate, issuer = make_gate()
    result = gate.trace(facts(issuer.mint("reader_valid")), "search_tickets")
    assert result.denial is None
    assert [d.stage for d in result.decisions] == ["tls", "origin", "rate", "token", "scope", "tool"]


def test_reader_is_denied_at_scope_for_close_ticket():
    gate, issuer = make_gate()
    result = gate.trace(facts(issuer.mint("reader_valid")), "close_ticket")
    assert result.denial is not None
    assert result.denial.stage == "scope"
    assert result.denial.code == "INSUFFICIENT_SCOPE"


def test_missing_token_stops_at_token_and_never_reaches_scope():
    gate, _ = make_gate()
    result = gate.trace(facts(None), "close_ticket")
    assert result.denial.stage == "token"
    assert all(d.stage != "scope" for d in result.decisions)
    pairs = dict(fill_skipped(result.decisions))
    assert pairs["scope"] is None and pairs["tool"] is None


def test_cross_origin_stops_before_the_token_is_even_read():
    gate, issuer = make_gate()
    result = gate.trace(facts(issuer.mint("writer_valid"), origin="https://evil.example"), "close_ticket")
    assert result.denial.stage == "origin"
    assert [d.stage for d in result.decisions] == ["tls", "origin"]


def test_rate_limit_stops_before_token_validation():
    settings = Settings(database_url="x", allowed_hosts=("127.0.0.1:5222",), allowed_origins=(ORIGIN,))
    issuer = LocalTestIssuer(settings)
    validator = JwtValidator(settings, PyJWKSet.from_dict(issuer.jwks()))
    gate = Gate(settings, validator, TokenBucket(per_minute=1, clock=lambda: 0.0))
    gate.admit(facts(None, client_key="ip"))
    result = gate.admit(facts(issuer.mint("reader_valid"), client_key="ip"))
    assert result.denial.stage == "rate"
    assert result.retry_after >= 1
