"""Capture the two MCP reads for a disposable sweep. Never export SDK metadata."""

import json

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def capture():
    async with streamable_http_client("http://mcp:8001/mcp") as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            outputs = {}
            for name in ("list_jobs", "get_morning_handoff"):
                result = await session.call_tool(name, {})
                if result.isError or not isinstance(result.structuredContent, dict):
                    raise RuntimeError(f"Cannot record {name}")
                if len(result.content) != 1 or json.loads(result.content[0].text) != result.structuredContent:
                    raise ValueError(f"Conflicting representations for {name}")
                outputs[name] = result.structuredContent
            return outputs
