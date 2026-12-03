"""Deadlines, bounded retries and unknown-outcome handling for downstream calls.

Reads get one total deadline split across at most (retries + 1) attempts. Writes get exactly one attempt. A
write that times out, or whose acknowledgement is lost, is reported as an unknown remote outcome and is
never retried, because the side effect may already have happened.
"""

import asyncio
from collections.abc import Awaitable, Callable
from typing import TypeVar

from ..telemetry import downstream_retries

T = TypeVar("T")


class DownstreamTimeout(Exception):
    """A read missed its total deadline after every bounded attempt."""


class UnknownRemoteOutcome(Exception):
    """A write may or may not have been applied."""


async def read_with_budget(operation: str, fn: Callable[[], Awaitable[T]], deadline_ms: int, max_retries: int) -> T:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + deadline_ms / 1000.0
    attempts = max_retries + 1
    for attempt in range(attempts):
        remaining = deadline - loop.time()
        if remaining <= 0:
            break
        per_attempt = remaining / (attempts - attempt)
        try:
            return await asyncio.wait_for(fn(), timeout=per_attempt)
        except TimeoutError:
            if attempt + 1 < attempts:
                downstream_retries.labels(operation=operation).inc()
    raise DownstreamTimeout(f"{operation} exceeded {deadline_ms} ms after bounded retries")


async def write_once(fn: Callable[[], Awaitable[T]], deadline_ms: int) -> T:
    try:
        return await asyncio.wait_for(fn(), timeout=deadline_ms / 1000.0)
    except TimeoutError as exc:
        raise UnknownRemoteOutcome("write deadline passed; the outcome is unknown") from exc
