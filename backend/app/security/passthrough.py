"""No token passthrough. The inbound access token is never forwarded to a downstream system.

Downstream calls carry the server's own service credential plus the verified subject as a header, so the
downstream cannot be tricked into accepting a token that was issued for this MCP resource. Every outbound
header set is checked for the inbound token before it is sent.
"""

from .stage import Decision


class PassthroughError(RuntimeError):
    """Raised before sending when an outbound header would carry the caller's token."""


def build_downstream_headers(service_token: str, subject: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {service_token}", "X-Verified-Subject": subject}


def assert_no_passthrough(headers: dict[str, str], inbound_token: str | None) -> None:
    if not inbound_token:
        return
    for value in headers.values():
        if inbound_token in value:
            raise PassthroughError("Inbound token must not be forwarded downstream")


def passthrough_decision(forwarded: bool) -> Decision:
    if forwarded:
        return Decision.deny("tool", "INTERNAL", 500, "Blocked: token passthrough detected")
    return Decision.allow("tool", "Downstream call uses the service credential only")
