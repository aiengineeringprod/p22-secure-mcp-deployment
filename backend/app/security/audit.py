"""Audit identity. The subject is hashed so the trail links decisions without storing identifiers in clear text.

Audit rows never contain token text, the Authorization header or ticket bodies.
"""

import hashlib


def subject_hash(subject: str | None) -> str:
    if not subject:
        return "anonymous"
    return hashlib.sha256(subject.encode()).hexdigest()[:16]
