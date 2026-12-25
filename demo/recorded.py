"""Capture MCP responses for a disposable sweep. Never export SDK metadata."""

import json

import httpx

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


async def explorer():
    """Exercise one receipt after both read snapshots on the disposable stack."""
    arguments = {"name": "fin-mesh-03", "request_id": "425f3910-2c55-42aa-9b19-284244c51f8a"}
    tool = "create_pending_job"
    async with streamable_http_client("http://mcp:8001/mcp") as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            catalog = await session.list_tools()
            schemas = {item.name: item.inputSchema for item in catalog.tools}
            assert set(schemas) == {"list_jobs", "get_morning_handoff", tool}
            created = (await session.call_tool(tool, arguments)).structuredContent
            assert created == dict(id=created["id"], name=arguments["name"],
                                   current_status="PENDING", replayed=False)
            replayed = (await session.call_tool(tool, arguments)).structuredContent
            assert replayed == created | {"replayed": True}

            async with httpx.AsyncClient(base_url="http://backend:8000/api/jobs/", trust_env=False) as http:
                path = f"{created['id']}/"
                page = (await http.get(path + "history/")).raise_for_status().json()
                assert page["job"]["name"] == arguments["name"]
                assert len(page["results"]) == 1 and page["results"][0]["status_type"] == "PENDING"
                assert (await http.delete(path)).status_code == 204
                late = await session.call_tool(tool, arguments)
                assert late.isError and len(late.content) == 1
                message = late.content[0].text
                assert message == "The original job was deleted. Its request_id remains reserved."
                assert (await http.get(path + "history/")).status_code == 404

            return dict(schemas=schemas, arguments=arguments, created=created, replayed=replayed,
                        lateError=message)
