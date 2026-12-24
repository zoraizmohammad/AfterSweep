"""Call the real MCP service from the synchronous Playwright test."""

from anyio.from_thread import start_blocking_portal
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def _call(name, arguments):
    async with streamable_http_client("http://mcp:8001/mcp") as (read, write, _):
        async with ClientSession(read, write) as session:
            server = await session.initialize()
            assert server.serverInfo.name == "AfterSweep"
            return await session.call_tool(name, arguments)


def call_tool(name, arguments):
    # Playwright already runs an event loop on the calling thread.
    with start_blocking_portal() as portal:
        return portal.call(_call, name, arguments)
