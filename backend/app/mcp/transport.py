"""Streamable HTTP transport for /mcp. Stateless with JSON responses: any replica can serve any POST.

The FastAPI route runs the gate first, then hands the raw ASGI exchange to the SDK session manager.
"""

from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from starlette.responses import Response
from starlette.types import Receive, Scope, Send


class McpPassthrough(Response):
    def __init__(self, manager: StreamableHTTPSessionManager):
        super().__init__(status_code=200)
        self.manager = manager

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        await self.manager.handle_request(scope, receive, send)


def make_session_manager(server) -> StreamableHTTPSessionManager:
    return StreamableHTTPSessionManager(app=server, json_response=True, stateless=True)
