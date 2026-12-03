"""The official mcp Python client over real HTTP against the running server, with a bearer token."""

import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

pytestmark = pytest.mark.db


async def test_official_client_lists_tools_and_calls_search(live_server):
    application, url = live_server
    token = application.state.issuer.mint("reader_valid")
    async with streamablehttp_client(url, headers={"Authorization": f"Bearer {token}"}) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            assert {t.name for t in tools.tools} == {"search_tickets", "get_ticket", "close_ticket"}
            result = await session.call_tool("search_tickets", {"limit": 3})
            assert result.isError is False


async def test_official_client_without_a_token_is_refused(live_server):
    _, url = live_server
    with pytest.raises(Exception):  # noqa: B017 - the SDK raises its own transport error type
        async with streamablehttp_client(url) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
