"""Real network check. Send a bearer key only to the official hosted endpoint or local test server."""

import asyncio
import os
import sys
from urllib.parse import urlsplit

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client


async def probe(url, mode):
    headers = {}
    if url == "https://tickerlight-mcp.jimmywang000.chatgpt.site/api/mcp":
        headers["Authorization"] = "Bearer " + os.environ["TICKERLIGHT_ACCESS_TOKEN"]
    elif url == "http://127.0.0.1:8899/api/mcp":
        headers["Authorization"] = "Bearer " + os.environ["TICKERLIGHT_LOCAL_ACCESS_TOKEN"]
    async with (
        httpx2.AsyncClient(headers=headers, timeout=60) as http,
        Client(
            streamable_http_client(url, http_client=http),
            mode=mode,
            read_timeout_seconds=60,
        ) as client,
    ):
        tools = (await client.list_tools()).tools
        if len(tools) != (26 if url.endswith("/api/mcp") else 11) or not all(
            t.annotations.read_only_hint for t in tools
        ):
            raise RuntimeError("Unexpected tool catalog")
        print(client.protocol_version, len(tools), "read-only tools", flush=True)

        async def call(name, **kwargs):
            r = await client.call_tool(name, kwargs)
            if r.is_error or not r.structured_content:
                raise RuntimeError("Protocol call failed: " + name)
            data = r.structured_content
            if data["mode"] != "public":
                raise RuntimeError("Unexpected provider mode")
            print(name, kwargs.get("code", ""), data["status"], flush=True)
            return data

        await call("coverage")
        if url.endswith("/api/mcp"):
            for provider, close in (("CSMAR", "Clsprc"), ("RESSET", "Clpr")):
                guide = (await call("research_schema", dataset=provider))["data"]
                if (
                    guide["availability"] != "schema_only"
                    or guide["subscription_rows"] is not False
                    or guide["required"]["close"] != close
                ):
                    raise RuntimeError("Unexpected data guide")
            extras = {
                "factor_profile": {"code": "NVDA", "benchmark": "QQQ"},
                "factor_screen": {"codes": ["HK.00700", "HK.09988", "HK.01810"]},
                "attention_trend": {"code": "HK.00700"},
                "developer_activity": {"package": "typescript"},
                "hk_merchandise_trade": {"metric": "imports"},
                "hk_container_throughput": {},
                "hk_electricity_consumption": {"metric": "industrial"},
                "jp_semiconductor_shipments": {"metric": "memory"},
                "hk_car_registrations": {"make": "BYD"},
                "margin_activity": {"code": "SH.600519"},
            }
            if not set(extras).issubset(t.name for t in tools):
                raise RuntimeError("Missing research tools")
            for name, args in extras.items():
                signal = await call(name, **args)
                if not signal["data"] or not signal["snapshot_id"]:
                    print(
                        f"{name}: missing evidence; no verification possible",
                        flush=True,
                    )
                    continue
                replay = await call(
                    "verify_research", snapshot_id=signal["snapshot_id"]
                )
                if (
                    not replay["data"]
                    or not replay["data"]["matched"]
                    or replay["asof"] != signal["asof"]
                ):
                    raise RuntimeError(f"Signal replay failed for {name}")
                print(
                    name,
                    signal["data"]["source"],
                    signal["data"]["through"],
                    "replayed",
                    flush=True,
                )
        for code in ("QQQ", "HK.00700", "SH.600519", "SZ.300750"):
            quote = await call("market_snapshot", code=code)
            if not quote["data"]:
                raise RuntimeError(f"No observation for {code}")
            print(quote["data"]["source"], quote["data"]["state"], flush=True)
        r = await call(
            "research_brief", code="QQQ", benchmark="SPY", include_news=False
        )
        if (
            not r["data"]
            or not r["data"]["quote"]["eligible"]
            or not r["data"]["comparison"]
        ):
            raise RuntimeError(
                "Transport works but no aligned live-source evidence for QQQ/SPY"
            )
        for tool in ("follow_up", "verify_research"):
            check = await call(tool, snapshot_id=r["snapshot_id"])
            if check["snapshot_id"] != r["snapshot_id"] or check["asof"] != r["asof"]:
                raise RuntimeError("Snapshot mismatch")
        if not check["data"]["matched"]:
            raise RuntimeError("Failed to reproduce")
        print("Verified same-window study and replay", flush=True)


async def main():
    url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8877/mcp"
    parsed = urlsplit(url)
    if (
        parsed.path not in ("/mcp", "/api/mcp")
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or not (
            parsed.scheme == "https"
            or parsed.scheme == "http"
            and parsed.hostname == "127.0.0.1"
        )
    ):
        raise ValueError("Use a trusted HTTPS /mcp endpoint or local loopback")
    for mode in ("2026-07-28", "legacy"):
        await probe(url, mode)


if __name__ == "__main__":
    asyncio.run(main())
