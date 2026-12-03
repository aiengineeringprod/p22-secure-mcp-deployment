"""TLS control. In production TLS terminates at the Container Apps ingress, which sets X-Forwarded-Proto.

Only trust that header when TRUST_FORWARDED_PROTO is set, because a client can send it directly.
When REQUIRE_HTTPS is set, a plaintext request is refused and HSTS is sent on every response.
"""

from ..config import Settings
from .stage import Decision

HSTS_VALUE = "max-age=31536000; includeSubDomains"


def effective_scheme(settings: Settings, scheme: str, forwarded_proto: str | None) -> str:
    if settings.trust_forwarded_proto and forwarded_proto:
        return forwarded_proto.split(",")[0].strip().lower()
    return scheme.lower()


def check_transport(settings: Settings, scheme: str, forwarded_proto: str | None) -> Decision:
    if not settings.require_https:
        return Decision.allow("tls", "HTTPS not required in this configuration")
    if effective_scheme(settings, scheme, forwarded_proto) != "https":
        return Decision.deny("tls", "TRANSPORT_INSECURE", 403, "Requests must use HTTPS")
    return Decision.allow("tls", "Request arrived over HTTPS")
