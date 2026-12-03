"""Bearer extraction, redaction of secrets in telemetry, and the no-passthrough guard."""

import pytest

from app.security.bearer import extract_bearer
from app.security.passthrough import PassthroughError, assert_no_passthrough, build_downstream_headers
from app.security.redaction import REDACTED, redact_fields, redact_text


@pytest.mark.parametrize("header", [None, "", "Basic abc", "Bearer", "Bearer a b", "Bearer   "])
def test_malformed_or_missing_authorization_is_refused(header):
    token, decision = extract_bearer(header)
    assert token is None
    assert decision is not None and not decision.allowed
    assert decision.http_status == 401


def test_bearer_scheme_is_case_insensitive_and_trimmed():
    token, decision = extract_bearer("bearer  abc.def.ghi ")
    assert token == "abc.def.ghi"
    assert decision is None


def test_jwt_shaped_text_is_redacted_from_logs():
    text = "failed for eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiJ4In0.c2lnbmF0dXJl and Bearer abc123"
    cleaned = redact_text(text)
    assert "eyJhbGci" not in cleaned
    assert "abc123" not in cleaned
    assert REDACTED in cleaned


def test_secret_named_fields_are_redacted_recursively():
    value = {"authorization": "Bearer x", "detail": {"token": "t", "tool": "close_ticket"}, "rows": [{"password": "p"}]}
    cleaned = redact_fields(value)
    assert cleaned["authorization"] == REDACTED
    assert cleaned["detail"]["token"] == REDACTED
    assert cleaned["detail"]["tool"] == "close_ticket"
    assert cleaned["rows"][0]["password"] == REDACTED


def test_downstream_headers_carry_the_service_credential_and_subject_only():
    headers = build_downstream_headers("svc-credential", "svc-analyst-01")
    assert headers == {"Authorization": "Bearer svc-credential", "X-Verified-Subject": "svc-analyst-01"}


def test_passthrough_guard_refuses_a_forwarded_inbound_token():
    inbound = "inbound.user.token"
    with pytest.raises(PassthroughError):
        assert_no_passthrough({"Authorization": f"Bearer {inbound}"}, inbound)


def test_passthrough_guard_allows_service_headers_without_the_inbound_token():
    assert_no_passthrough(build_downstream_headers("svc", "sub"), "inbound.user.token")
    assert_no_passthrough({"Authorization": "Bearer x"}, None)
