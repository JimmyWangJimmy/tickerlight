"""TickerLight MCP stdio entry point. Never start the desktop runtime."""

import argparse
import asyncio
import json
import sys

from mcp import types
from mcp.server import Server
from mcp.server.stdio import stdio_server
from pydantic import ValidationError

from . import mcp_contract as t
from .mcp_backend import Backend

from .mcp_tools import TOOLS, INSTRUCTIONS


def build(mode):
    service = Backend(mode)
    server = Server("tickerlight", version="1.0.0", instructions=INSTRUCTIONS)

    @server.list_tools()
    async def tools():
        return [
            types.Tool(
                name=name,
                description=desc,
                inputSchema=args.model_json_schema(),
                outputSchema=t.Result[data].model_json_schema(),
                annotations=types.ToolAnnotations(
                    readOnlyHint=True,
                    destructiveHint=False,
                    openWorldHint=mode != "demo"
                    and name
                    not in (
                        "coverage",
                        "resolve_symbol",
                        "verify_research",
                        "follow_up",
                    ),
                ),
            )
            for name, (args, data, desc) in TOOLS.items()
        ]

    @server.call_tool(validate_input=False)
    async def call(name, arguments):
        def fail(message):
            return types.CallToolResult(
                isError=True, content=[types.TextContent(type="text", text=message)]
            )

        if name not in TOOLS:
            return fail("Unknown research tool.")
        model, output, _ = TOOLS[name]
        try:
            args = model.model_validate(arguments)
        except ValidationError:
            return fail("Invalid parameters. See the tool schema.")
        try:
            result = await asyncio.wait_for(
                asyncio.to_thread(service.execute, name, args), timeout=26
            )
            # Keep required nullable fields in the public contract.
            data = t.Result[output].model_validate(result).model_dump(mode="json")
            content = json.dumps(
                data, ensure_ascii=False, allow_nan=False, separators=(",", ":")
            )
            if len(content.encode()) > 48000:
                return fail("Result too large. Reduce limit.")
        except TimeoutError:
            return fail("Timeout. Retry later.")
        except Exception:
            return fail("Invalid provider result. Do not infer missing data.")
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=content)],
            structuredContent=data,
        )

    return server


async def serve(mode):
    app = build(mode)
    async with stdio_server() as (reader, writer):
        await app.run(reader, writer, app.create_initialization_options())


async def check(mode):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    params = StdioServerParameters(
        command=sys.executable,
        args=["-I", "-m", "tickerlight.mcp_server", "--mode", mode],
    )
    async with stdio_client(params) as streams, ClientSession(*streams) as client:
        await client.initialize()
        tools = await client.list_tools()
        if len(tools.tools) != len(TOOLS):
            raise RuntimeError("tool list mismatch")

        async def run(name, **kwargs):
            result = await client.call_tool(name, kwargs)
            data = result.structuredContent
            if result.isError or not data or data["status"] not in ("ok", "partial"):
                raise RuntimeError("Check failed at " + name)
            print(name, data["summary"])
            return data

        print("TickerLight MCP", len(tools.tools), "tools", mode)
        r = await run(
            "research_brief", code="NVDA", benchmark="AAPL", include_news=False
        )
        await run("follow_up", snapshot_id=r["snapshot_id"], task="challenge")
        await run("verify_research", snapshot_id=r["snapshot_id"])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--mode", choices=("public", "demo", "opend", "mixed"), default="public"
    )
    p.add_argument(
        "--check", action="store_true", help="run an MCP client round trip and exit"
    )
    opts = p.parse_args()
    asyncio.run(check(opts.mode) if opts.check else serve(opts.mode))


if __name__ == "__main__":
    main()
