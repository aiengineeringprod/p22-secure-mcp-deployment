"""Deadlines, bounded read retries, and unknown outcomes for writes. No database needed."""

import asyncio

import pytest

from app.downstream.resilience import DownstreamTimeout, UnknownRemoteOutcome, read_with_budget, write_once


async def test_read_succeeds_on_a_later_attempt_within_the_retry_bound():
    calls = {"n": 0}

    async def flaky():
        calls["n"] += 1
        if calls["n"] == 1:
            await asyncio.sleep(10)
        return "ok"

    assert await read_with_budget("probe", flaky, deadline_ms=500, max_retries=2) == "ok"
    assert calls["n"] == 2


async def test_read_gives_up_at_the_total_deadline_not_per_attempt():
    calls = {"n": 0}

    async def always_slow():
        calls["n"] += 1
        await asyncio.sleep(10)

    loop = asyncio.get_running_loop()
    started = loop.time()
    with pytest.raises(DownstreamTimeout):
        await read_with_budget("probe", always_slow, deadline_ms=300, max_retries=2)
    assert loop.time() - started < 0.6
    assert calls["n"] == 3  # bounded: one try plus two retries, never more


async def test_read_raises_the_original_error_without_retrying_it():
    async def broken():
        raise ValueError("bad row")

    with pytest.raises(ValueError):
        await read_with_budget("probe", broken, deadline_ms=500, max_retries=2)


async def test_write_timeout_is_an_unknown_outcome_and_is_attempted_once():
    calls = {"n": 0}

    async def slow_write():
        calls["n"] += 1
        await asyncio.sleep(10)

    with pytest.raises(UnknownRemoteOutcome):
        await write_once(slow_write, deadline_ms=100)
    assert calls["n"] == 1


async def test_successful_write_returns_its_value():
    async def ok():
        return {"status": "closed"}

    assert await write_once(ok, deadline_ms=500) == {"status": "closed"}
