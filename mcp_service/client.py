"""Check the backend and establish a real MCP session over the Compose network."""

import asyncio

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


HEALTH_URL = "http://backend:8000/health/"
MCP_URL = "http://mcp:8001/mcp"


async def main() -> None:
    async with asyncio.timeout(15), httpx.AsyncClient(timeout=5, trust_env=False) as http:
        response = await http.get(HEALTH_URL)
        response.raise_for_status()
        if response.json() != {"database": "postgresql"}:
            raise RuntimeError("Backend health check did not confirm PostgreSQL")
        print("Backend health OK, database=postgresql")

        transport = streamable_http_client(MCP_URL, http_client=http)
        async with transport as (read, write, session_id):
            async with ClientSession(read, write) as session:
                result = await session.initialize()
                if result.serverInfo.name != "AfterSweep" or not session_id():
                    raise RuntimeError("Expected an AfterSweep MCP session")
                listing = await session.list_tools()
                if listing.tools or listing.nextCursor:
                    raise RuntimeError("Expected an empty MCP tool list")
                print(
                    f"MCP initialized, server={result.serverInfo.name} "
                    f"protocol={result.protocolVersion} tools=0"
                )


if __name__ == "__main__":
    asyncio.run(main())
