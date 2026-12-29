"""Run with the official Python MCP SDK and uvx. Pass --demo to disable data requests."""

import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    config = json.loads(Path(__file__).with_name("mcp.json").read_text())
    server = config["mcpServers"]["tickerlight"]
    if "--demo" in sys.argv:
        server["args"].extend(["--mode", "demo"])
    async with (
        stdio_client(StdioServerParameters(**server)) as streams,
        ClientSession(*streams) as client,
    ):
        await client.initialize()
        print([tool.name for tool in (await client.list_tools()).tools])

        async def ask(name, **args):
            result = await client.call_tool(name, args)
            if result.isError:
                raise RuntimeError(result.content[0].text)
            item = result.structuredContent
            print(item["mode"], item["status"], item["summary"], item["warnings"])
            if item["status"] not in ("ok", "partial"):
                raise RuntimeError("Evidence unavailable")
            return item

        study = await ask(
            "research_brief", code="QQQ", benchmark="SPY", include_news=False
        )
        key = study["snapshot_id"]
        print(study["data"]["comparison"])
        await ask("follow_up", snapshot_id=key, task="challenge")
        chart = await ask("price_history", code="QQQ", snapshot_id=key, limit=30)
        print(chart["data"]["columns"], len(chart["data"]["rows"]))
        await ask("verify_research", snapshot_id=key)


if __name__ == "__main__":
    asyncio.run(main())
