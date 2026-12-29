import assert from "node:assert/strict";
import test from "node:test";
import api from "./dist.mjs";
import { memory } from "./local.mjs";
const DB = memory(),
  v = "2026-07-28",
  old = "2025-11-25";
const issue = async (
  user,
  method = "POST",
  id = "",
  origin = "https://example.org",
) =>
  api.fetch(
    new Request("https://example.org/api/keys" + id, {
      method,
      headers: {
        origin,
        "x-tickerlight-action": "keys",
        ...(user
          ? {
              "oai-authenticated-user-id": user,
              "oai-authenticated-user-email": user + "@example.invalid",
            }
          : {}),
      },
    }),
    { DB },
  );
const auth = (key) => ({ Authorization: "Bearer " + key });
const first = await (await issue("one")).json();
const second = await (await issue("two")).json();
const call = async (method, p = {}, sid = null, more = {}) => {
  const headers = { "content-type": "application/json", ...auth(first.key) };
  if (sid) {
    headers["mcp-session-id"] = sid;
    headers["mcp-protocol-version"] = old;
  } else if (method !== "initialize") {
    headers["mcp-protocol-version"] = v;
    headers["mcp-method"] = method;
    if (p.name) headers["mcp-name"] = p.name;
    p = { ...p, _meta: { "io.modelcontextprotocol/protocolVersion": v } };
  }
  return api.fetch(
    new Request("https://example.org/api/mcp", {
      method: "POST",
      headers: { ...headers, ...more },
      body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params: p }),
    }),
    { DB },
  );
};
const tool = async (name, args, sid) =>
  (await (await call("tools/call", { name, arguments: args }, sid)).json())
    .result;
const init = async () =>
  (
    await call("initialize", {
      protocolVersion: old,
      clientInfo: { name: "test", version: "1" },
      capabilities: {},
    })
  ).headers.get("mcp-session-id");
test("wire contracts and bad input", async () => {
  assert.equal((await call("server/discover")).status, 200);
  const list = (await (await call("tools/list")).json()).result.tools;
  assert.equal(list.length, 11);
  assert.ok(list.every((t) => t.annotations.readOnlyHint && t.outputSchema));
  assert.equal(
    (await call("tools/list", {}, {}, { origin: "https://untrusted.invalid" }))
      .status,
    403,
  );
  assert.equal(
    (await call("tools/list", {}, null, { "mcp-method": "tools/call" })).status,
    400,
  );
  assert.equal(
    (await tool("market_snapshot", { code: "QQQ", url: "https://invalid" }))
      .isError,
    true,
  );
  assert.equal(
    (await tool("price_history", { code: "QQQ", limit: 121 })).isError,
    true,
  );
  assert.equal(
    (await tool("resolve_symbol", { code: "腾讯" })).structuredContent.data[0]
      .code,
    "HK.00700",
  );
  assert.equal(
    (await tool("resolve_symbol", { code: "阿里" })).structuredContent.status,
    "ambiguous",
  );
  assert.equal(
    (await tool("market_snapshot", { code: "file:///" })).structuredContent
      .status,
    "unavailable",
  );
  assert.equal(
    (await call("tools/list", { x: "X".repeat(17000) })).status,
    413,
  );
});
test("both sessions, pinned evidence, gap handling, expiry and replay", async (t) => {
  const a = await init(),
    b = await init();
  assert.notEqual(a, b);
  t.mock.method(Date, "now", () => Date.parse("2025-03-18T14:00:10Z"));
  let count = 0;
  t.mock.method(globalThis, "fetch", async (url) => {
    count++;
    const c = url.split("=")[1],
      code = c.slice(2);
    if (url.includes("qt.gtimg.cn")) {
      const f = Array(31).fill("0");
      f[2] = code + ".OQ";
      f[3] = "102";
      f[4] = "100";
      f[30] = "20250318100000";
      return new Response("v_" + c + '="' + f.join("~") + '";');
    }
    const data = Array.from({ length: 11 }, (_, i) =>
      i === 10
        ? "1000 102 1000"
        : String(950 + i).padStart(4, "0") +
          " " +
          (code === "SPY" ? 100 : 98 + i / 3) +
          " 100",
    );
    return Response.json({
      data: { [c]: { data: { date: "20250318", data } } },
    });
  });
  const args = { code: "QQQ", benchmark: "SPY", include_news: false };
  const study = (await tool("research_brief", args, a)).structuredContent;
  assert.equal(study.data.comparison.minutes, 10);
  const frozen = { snapshot_id: study.snapshot_id };
  assert.ok(frozen.snapshot_id);
  assert.equal(
    (await tool("follow_up", frozen, b)).structuredContent.status,
    "unavailable",
  );
  assert.equal(
    (await tool("follow_up", frozen)).structuredContent.status,
    "unavailable",
  );
  assert.equal(
    (await tool("verify_research", frozen, a)).structuredContent.data.matched,
    true,
  );
  assert.equal(
    (await tool("price_history", { ...frozen, code: "QQQ" }, a))
      .structuredContent.data.rows.length,
    11,
  );
  const modern = (await tool("research_brief", args)).structuredContent;
  const v2params = {
    name: "follow_up",
    arguments: { snapshot_id: modern.snapshot_id },
  };
  const other = await (
    await call("tools/call", v2params, null, auth(second.key))
  ).json();
  assert.equal(other.result.structuredContent.status, "unavailable");
  assert.equal((await call("tools/list", {}, a, auth(second.key))).status, 404);
  assert.equal(count, 8);
  t.mock.method(Date, "now", () => Date.parse("2025-03-18T14:11:10Z"));
  assert.equal(
    (await tool("follow_up", frozen, a)).structuredContent.status,
    "unavailable",
  );
  await api.fetch(
    new Request("https://example.org/api/mcp", {
      method: "DELETE",
      headers: { "mcp-session-id": a, ...auth(first.key) },
    }),
    { DB },
  );
  assert.equal((await call("tools/list", {}, a)).status, 404);
});
test("transient retries, no fake prices or retry on quota denial", async (t) => {
  let n = 0;
  t.mock.method(
    globalThis,
    "fetch",
    async () => new Response("", { status: ++n === 1 ? 503 : 429 }),
  );
  assert.equal(
    (await tool("market_snapshot", { code: "QQQ" })).structuredContent.status,
    "unavailable",
  );
  assert.equal(n, 2);
  await tool("market_snapshot", { code: "QQQ" });
  assert.equal(n, 3);
});
test("daily fallback checks identity, excludes missing days and reports its own basis", async (t) => {
  let ticker = "0700.HK";
  t.mock.method(globalThis, "fetch", async (url) => {
    if (url.includes("gtimg.cn")) return Response.json({ data: {} });
    assert.match(url, /chart\/0700\.HK\?/);
    return Response.json({
      chart: {
        result: [
          {
            meta: { symbol: ticker, currency: "HKD" },
            timestamp: [1699234200, 1699320600, 1699407000],
            indicators: {
              quote: [
                {
                  open: [10, null, 11],
                  high: [11, 10, 13],
                  low: [9, 10, 10],
                  close: [10, 10, 12],
                  volume: [100, 40, 120],
                },
              ],
            },
          },
        ],
      },
    });
  });
  const args = { code: "HK.00700", period: "day", limit: 2 };
  const daily = (await tool("price_history", args)).structuredContent.data;
  assert.equal(daily.source, "Yahoo Finance");
  assert.equal(daily.rows.length, 2);
  assert.equal(daily.rows[1][4], 12);
  ticker = "0005.HK";
  assert.equal(
    (await tool("price_history", args)).structuredContent.status,
    "unavailable",
  );
});
test("closed by default and user boundaries", async () => {
  for (const path of ["/api/mcp", "/mcp"]) {
    for (const method of ["GET", "POST", "DELETE"]) {
      const r = await api.fetch(
        new Request("https://example.org" + path, { method }),
        { DB },
      );
      assert.equal(r.status, 401);
      assert.match(r.headers.get("www-authenticate"), /^Bearer/);
    }
  }
  assert.equal((await issue(null)).status, 401);
  assert.equal(
    (await issue("two", "POST", "", "https://another.example")).status,
    403,
  );
  const list = await (await issue("two", "GET")).json();
  assert.deepEqual(Object.keys(list.keys[0]).sort(), [
    "created",
    "expires",
    "id",
  ]);
  assert.equal(list.keys.length, 1);
  assert.equal((await issue("one", "DELETE", "/" + second.id)).status, 404);
  assert.equal(
    (await call("tools/list", {}, null, auth("tl_" + "0".repeat(64)))).status,
    401,
  );
});
test("cap, revoke, expire and reject existing sessions", async (t) => {
  for (let i = 0; i < 5; i++) assert.equal((await issue("cap")).status, 201);
  assert.equal((await issue("cap")).status, 409);
  const third = await (await issue("three")).json();
  const headers = auth(third.key);
  assert.equal((await call("tools/list", {}, null, headers)).status, 200);
  const start = await call(
    "initialize",
    {
      protocolVersion: old,
      clientInfo: { name: "qa", version: "1" },
      capabilities: {},
    },
    null,
    headers,
  );
  const sid = start.headers.get("mcp-session-id");
  assert.ok(sid);
  assert.equal((await issue("three", "DELETE", "/" + third.id)).status, 200);
  assert.equal((await call("tools/list", {}, sid, headers)).status, 401);
  assert.equal((await call("tools/list", {}, null, headers)).status, 401);
  t.mock.method(Date, "now", () => first.expires * 1000);
  assert.equal((await call("tools/list")).status, 401);
});
