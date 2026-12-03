"""TLS and origin controls, and token-bucket rate limiting, tested without a database."""

from app.config import Settings
from app.security.origin import check_origin
from app.security.rate_limit import TokenBucket, check_rate
from app.security.tls import check_transport, effective_scheme

ALLOWED = ("127.0.0.1:5222", "localhost:8222", "api:8000")


def settings(**kw) -> Settings:
    base = {"database_url": "x", "allowed_hosts": ALLOWED, "allowed_origins": ("http://127.0.0.1:5222",)}
    base.update(kw)
    return Settings(**base)


def test_origin_allowlist_accepts_listed_host_and_origin():
    decision = check_origin(settings(), "127.0.0.1:5222", "http://127.0.0.1:5222")
    assert decision.allowed


def test_origin_trailing_slash_and_case_are_normalised():
    assert check_origin(settings(), "127.0.0.1:5222", "HTTP://127.0.0.1:5222/").allowed


def test_no_origin_header_is_allowed_for_non_browser_clients():
    decision = check_origin(settings(), "api:8000", None)
    assert decision.allowed
    assert "no browser Origin" in decision.reason


def test_rebinding_host_is_refused():
    decision = check_origin(settings(), "attacker.example:5222", None)
    assert not decision.allowed
    assert decision.code == "HOST_NOT_ALLOWED"
    assert decision.http_status == 403


def test_missing_host_is_refused():
    assert check_origin(settings(), None, None).code == "HOST_NOT_ALLOWED"


def test_cross_origin_browser_request_is_refused_even_with_allowed_host():
    decision = check_origin(settings(), "127.0.0.1:5222", "https://evil.example")
    assert not decision.allowed
    assert decision.code == "ORIGIN_NOT_ALLOWED"


def test_https_is_not_required_by_default():
    assert check_transport(settings(), "http", None).allowed


def test_plaintext_is_refused_when_https_is_required():
    decision = check_transport(settings(require_https=True), "http", None)
    assert not decision.allowed
    assert decision.code == "TRANSPORT_INSECURE"


def test_https_is_accepted_when_required():
    assert check_transport(settings(require_https=True), "https", None).allowed


def test_forwarded_proto_is_ignored_unless_the_proxy_is_trusted():
    untrusted = settings(require_https=True, trust_forwarded_proto=False)
    assert not check_transport(untrusted, "http", "https").allowed
    trusted = settings(require_https=True, trust_forwarded_proto=True)
    assert check_transport(trusted, "http", "https").allowed
    assert effective_scheme(trusted, "http", "HTTPS, http").lower() == "https"


def test_token_bucket_allows_capacity_then_refuses_with_retry_after():
    now = {"t": 0.0}
    bucket = TokenBucket(per_minute=3, clock=lambda: now["t"])
    assert [bucket.take("ip-1")[0] for _ in range(3)] == [True, True, True]
    allowed, retry = bucket.take("ip-1")
    assert allowed is False
    assert retry >= 1


def test_token_bucket_refills_over_time_and_isolates_clients():
    now = {"t": 0.0}
    bucket = TokenBucket(per_minute=60, clock=lambda: now["t"])
    for _ in range(60):
        bucket.take("ip-a")
    assert bucket.take("ip-a")[0] is False
    assert bucket.take("ip-b")[0] is True  # another client is unaffected
    now["t"] += 1.0  # one token per second at 60 per minute
    assert bucket.take("ip-a")[0] is True


def test_check_rate_returns_a_rate_decision():
    bucket = TokenBucket(per_minute=1, clock=lambda: 0.0)
    assert check_rate(bucket, "c")[0].allowed
    decision, retry = check_rate(bucket, "c")
    assert decision.code == "RATE_LIMITED" and decision.http_status == 429 and retry >= 1
