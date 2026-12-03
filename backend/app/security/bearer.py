"""Bearer token extraction (RFC 6750). Only the Authorization header is accepted; query strings are not."""

from .stage import Decision


def extract_bearer(authorization: str | None) -> tuple[str | None, Decision | None]:
    if not authorization:
        return None, Decision.deny(
            "token", "UNAUTHENTICATED", 401, "No bearer token; send Authorization: Bearer <token>"
        )
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip() or " " in token.strip():
        return None, Decision.deny("token", "INVALID_TOKEN", 401, "Authorization must be a single Bearer token")
    return token.strip(), None
