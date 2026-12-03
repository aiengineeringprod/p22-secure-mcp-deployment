"""Shared fixtures. DB tests need TEST_DATABASE_URL naming a database whose name contains p22_test.

Without it, DB-backed tests are skipped and the unit tests still run.
"""

import asyncio
import os
import socket
import threading
import time

import httpx
import pytest
import sqlalchemy
import uvicorn
from sqlalchemy.ext.asyncio import create_async_engine

from app.main import create_app
from tests.support import make_settings


@pytest.fixture(scope="session")
def db_url() -> str:
    url = os.getenv("TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set; DB tests skipped")
    if "p22_test" not in url:
        raise RuntimeError("TEST_DATABASE_URL must name a database containing p22_test")
    return url


async def reset_database(url: str) -> None:
    engine = create_async_engine(url)
    async with engine.begin() as conn:
        await conn.execute(sqlalchemy.text("DROP TABLE IF EXISTS audit_events, idempotency_records, tickets CASCADE"))
    await engine.dispose()


@pytest.fixture
async def app(db_url):
    """Run the lifespan in its own task, as uvicorn does, so the MCP session manager's task group is
    entered and exited in one task."""
    await reset_database(db_url)
    application = create_app(make_settings(db_url))
    started = asyncio.Event()
    stop = asyncio.Event()

    async def run_lifespan():
        async with application.router.lifespan_context(application):
            started.set()
            await stop.wait()

    task = asyncio.create_task(run_lifespan())
    waiter = asyncio.create_task(started.wait())
    await asyncio.wait({task, waiter}, return_when=asyncio.FIRST_COMPLETED)
    waiter.cancel()
    if task.done():
        task.result()
    yield application
    stop.set()
    await task


@pytest.fixture
async def client(app):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


@pytest.fixture
def mint(app):
    """Mint a fixture token for a scenario from the app's local test issuer."""
    return lambda scenario, subject="svc-analyst-01": app.state.issuer.mint(scenario, subject=subject)


@pytest.fixture
def live_server(db_url):
    """The real app under uvicorn in a thread, for the official MCP client test over real HTTP."""
    asyncio.run(reset_database(db_url))
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    application = create_app(make_settings(db_url, allowed_hosts=("127.0.0.1", f"127.0.0.1:{port}")))
    server = uvicorn.Server(uvicorn.Config(application, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 15
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.05)
    if not server.started:
        raise RuntimeError("live MCP server did not start")
    yield application, f"http://127.0.0.1:{port}/mcp"
    server.should_exit = True
    thread.join(timeout=10)
