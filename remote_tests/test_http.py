"""Offline tests with real TCP, the official MCP SDK and fixed upstream inputs."""

import asyncio
import socket
import unittest
from unittest.mock import patch
import time

import httpx2
import uvicorn
from mcp import Client

from tickerlight import market, mcp_backend, remote


class Remote(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        host = "127.0.0.1:" + str(sock.getsockname()[1])
        self.url = f"http://{host}/mcp"
        self.srv = uvicorn.Server(
            uvicorn.Config(
                remote.make_app(host),
                ws="none",
                log_level="critical",
                access_log=False,
                proxy_headers=False,
                lifespan="on",
            )
        )
        self.task = asyncio.create_task(self.srv.serve(sockets=[sock]))
        async with asyncio.timeout(5):
            while not self.srv.started:
                await asyncio.sleep(0.02)

        def fixture(codes):
            return {c: dict(market.replay(c, 85), demo=False) for c in codes}, {}

        self.enterContext(patch.object(mcp_backend.feed, "quotes", side_effect=fixture))
        self.enterContext(
            patch.object(
                mcp_backend, "now", return_value=market.replay("usNVDA", 85)["ts"] + 1
            )
        )
        self.enterContext(patch.object(market, "minutes", return_value=[]))
        self.enterContext(
            patch.object(
                mcp_backend.feed, "get", side_effect=AssertionError("no network")
            )
        )

    async def asyncTearDown(self):
        self.srv.should_exit = True
        await asyncio.wait_for(self.task, 5)

    async def pair(self, mode, version):
        async with (
            Client(self.url, mode=mode) as one,
            Client(self.url, mode=mode) as two,
        ):
            self.assertEqual(one.protocol_version, version)
            for c in [one, two]:
                spec = await c.list_tools()
                self.assertEqual(len(spec.tools), 11)
                self.assertTrue(
                    all(
                        t.annotations.read_only_hint and t.output_schema
                        for t in spec.tools
                    )
                )
            args = dict(code="NVDA", benchmark="AAPL", include_news=False)
            a, b = await asyncio.gather(
                *(c.call_tool("research_brief", args) for c in [one, two])
            )
            for result in [a, b]:
                self.assertFalse(result.is_error)
                self.assertEqual(
                    round(result.structured_content["data"]["comparison"]["excess"], 2),
                    3.67,
                )
            key = a.structured_content["snapshot_id"]
            self.assertNotEqual(key, b.structured_content["snapshot_id"])
            for name in ("follow_up", "verify_research", "price_history"):
                kw = {"snapshot_id": key}
                if name == "price_history":
                    kw["code"] = "NVDA"
                good = await one.call_tool(name, kw)
                self.assertEqual(good.structured_content["snapshot_id"], key)
                bad = await two.call_tool(name, kw)
                self.assertEqual(bad.structured_content["status"], "unavailable")
            wrong = await one.call_tool(
                "market_snapshot", {"code": "NVDA", "url": "http://localhost"}
            )
            self.assertTrue(wrong.is_error)
            denied = await one.call_tool("market_snapshot", {"code": "file:///example"})
            self.assertEqual(denied.structured_content["status"], "unavailable")

    async def test_latest(self):
        await self.pair("auto", "2026-07-28")

    async def test_legacy(self):
        await self.pair("legacy", "2025-11-25")

    async def test_limits(self):
        async with httpx2.AsyncClient(trust_env=False) as h:
            for headers, status in [
                ({"Host": "example.org"}, 421),
                ({"Origin": "https://example.org"}, 403),
                ({"Content-Encoding": "gzip"}, 415),
            ]:
                self.assertEqual(
                    (await h.post(self.url, headers=headers, json={})).status_code,
                    status,
                )
            self.assertEqual(
                (await h.post(self.url, content="X" * 17000)).status_code, 413
            )
            self.assertEqual((await h.get(self.url + "?bad=1")).status_code, 404)
            self.assertEqual(
                (await h.get(self.url.replace("/mcp", "/api/state"))).status_code, 404
            )
            for i in range(121):
                r = await h.post(
                    self.url, content=b"{}", headers={"X-Forwarded-For": str(i)}
                )
            self.assertEqual(r.status_code, 429)

    async def test_delete(self):
        headers = {"Accept": "application/json, text/event-stream"}
        async with httpx2.AsyncClient(trust_env=False, headers=headers) as h:
            packet = dict(
                jsonrpc="2.0",
                id=1,
                method="initialize",
                params=dict(
                    protocolVersion="2025-11-25",
                    capabilities={},
                    clientInfo=dict(name="test", version="1"),
                ),
            )
            init = await h.post(self.url, json=packet)
            self.assertEqual(init.status_code, 200)
            auth = {
                "mcp-session-id": init.headers["mcp-session-id"],
                "mcp-protocol-version": "2025-11-25",
            }
            self.assertIn(
                (await h.delete(self.url, headers=auth)).status_code, [200, 202, 204]
            )
            reply = await h.post(
                self.url,
                headers=auth,
                json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            )
            self.assertEqual(reply.status_code, 404)
        async with Client(self.url) as c:
            self.assertEqual(len((await c.list_tools()).tools), 11)

    async def test_expiry_and_concurrency(self):
        pool = remote.Pool()
        pool.entries["test"] = (time.monotonic() - 1, None, None, "fake")
        pool.expire()
        self.assertFalse(pool.entries)
        for _ in range(4):
            self.assertTrue(pool.slots.acquire(False))
        self.assertIsNone(pool.run(None, "coverage", None))


if __name__ == "__main__":
    unittest.main()
