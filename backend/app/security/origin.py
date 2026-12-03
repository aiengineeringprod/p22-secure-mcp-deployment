"""Origin and Host checks against DNS rebinding and cross-site requests.

A rebinding attack points a victim's browser at this server under an attacker's hostname, so the Host
header must be on the allowlist. A browser-issued Origin must also be on the allowlist. Requests with no
Origin (non-browser MCP clients) pass this check; they still need a valid bearer token.
"""

from ..config import Settings
from .stage import Decision


def check_origin(settings: Settings, host: str | None, origin: str | None) -> Decision:
    if not host or host.lower() not in {h.lower() for h in settings.allowed_hosts}:
        return Decision.deny("origin", "HOST_NOT_ALLOWED", 403, "Host header is not on the allowlist")
    if origin is not None:
        allowed = {o.rstrip("/").lower() for o in settings.allowed_origins}
        if origin.rstrip("/").lower() not in allowed:
            return Decision.deny("origin", "ORIGIN_NOT_ALLOWED", 403, "Origin is not on the allowlist")
        return Decision.allow("origin", "Host and Origin are on the allowlist")
    return Decision.allow("origin", "Host is on the allowlist; no browser Origin sent")
