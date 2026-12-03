"""The shared decision record every control returns. Denials carry a taxonomy code and an HTTP status."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Decision:
    stage: str
    allowed: bool
    code: str | None = None
    http_status: int | None = None
    reason: str = ""

    @classmethod
    def allow(cls, stage: str, reason: str) -> "Decision":
        return cls(stage=stage, allowed=True, reason=reason)

    @classmethod
    def deny(cls, stage: str, code: str, http_status: int, reason: str) -> "Decision":
        return cls(stage=stage, allowed=False, code=code, http_status=http_status, reason=reason)
