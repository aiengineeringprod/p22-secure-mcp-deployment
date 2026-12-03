"""MCP tool results: content, structuredContent and isError. Failures carry a taxonomy code and retry flag."""

import json
from typing import Any

from mcp.types import CallToolResult, TextContent
from pydantic import ValidationError

from ..contracts import ERROR_TAXONOMY


def ok(payload: dict[str, Any]) -> CallToolResult:
    return CallToolResult(
        content=[TextContent(type="text", text=json.dumps(payload, default=str, indent=2))],
        structuredContent=payload,
        isError=False,
    )


def fail(code: str, message: str, **extra: Any) -> CallToolResult:
    if code not in ERROR_TAXONOMY:
        raise ValueError(f"Unknown error category: {code}")
    error = {"code": code, "message": message, "retryable": ERROR_TAXONOMY[code][0], **extra}
    return CallToolResult(
        content=[TextContent(type="text", text=json.dumps({"error": error}, default=str))],
        structuredContent={"error": error},
        isError=True,
    )


def invalid_input(exc: ValidationError) -> CallToolResult:
    # Field names only: argument values are user content and are never echoed.
    fields = ", ".join(".".join(str(part) for part in err["loc"]) or "<root>" for err in exc.errors())
    return fail("validation", f"Invalid arguments: {fields}")
