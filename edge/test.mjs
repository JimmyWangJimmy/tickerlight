import assert from "node:assert/strict";
import test from "node:test";
import api from "./dist.mjs";
import { memory } from "./local.mjs";
const DB = memory(),
  v = "2026-07-28",
  old = "2025-11-25";
const origin = "https://example.org",
  resource = origin + "/api/mcp",
  redirect_uri = "https://chatgpt.com/connector_platform_oauth_redirect";
const logged = { "oai-authenticated-user-id": "test" };
const send = (path, p, user, options = {}) =>
  api.fetch(
    new Request(origin + path, {
      method: p ? "POST" : "GET",
      headers: {
        origin,
        ...(user ? { "oai-authenticated-user-id": user } : {}),
        ...options,
      },
      body: p ? new URLSearchParams(p) : undefined,
    }),
    { DB },
  );
const register = async (redirect = redirect_uri) =>
  api.fetch(
    new Request(origin + "/oauth/register", {
      method: "POST",
      body: JSON.stringify({
        redirect_uris: [redirect],
        token_endpoint_auth_method: "none",
      }),
    }),
    { DB },
  );
const auth = (key) => ({ Authorization: "Bearer " + key });
async function issue(user) {
  const { client_id } = await (await register()).json();
  const code_verifier = crypto.randomUUID().replaceAll("-", "").repeat(2);
  const code_challenge = Buffer.from(
    await crypto.subtle.digest(
      "SHA-256",
      new TextEncoder().encode(code_verifier),
    ),
  ).toString("base64url");
  const path =
    "/oauth/authorize?" +
    new URLSearchParams({
      resource,
      client_id,
      redirect_uri,
      state: "test",
      code_challenge,
      code_challenge_method: "S256",
      response_type: "code",
    });
  assert.equal((await send(path)).status, 303);
  const consent = await send(path, null, user);
  assert.equal(consent.headers.get("Referrer-Policy"), "strict-origin");
  const html = await consent.text();
  const nonce = html.match(/value="([a-f0-9]{64})"/)[1];
  assert.equal(
    (
      await send("/oauth/approve", { nonce, decision: "allow" }, user, {
        origin: "https://invalid.example",
      })
    ).status,
    403,
  );
  const uri = new URL(
    (
      await send("/oauth/approve", { nonce, decision: "allow" }, user)
    ).headers.get("location"),
  );
  assert.equal(uri.searchParams.get("iss"), origin);
  assert.equal(uri.searchParams.get("state"), "test");
  const params = {
    grant_type: "authorization_code",
    client_id,
    resource,
    code: uri.searchParams.get("code"),
    code_verifier,
    redirect_uri,
  };
  for (const change of [
    { resource: "https://invalid.example" },
    { code_verifier: "x".repeat(50) },
    { redirect_uri: "http://localhost:3000/callback" },
  ])
    assert.equal(
      (await send("/oauth/token", { ...params, ...change })).status,
      400,
    );
  const result = await (await send("/oauth/token", params)).json();
  assert.equal((await send("/oauth/token", params)).status, 400);
  assert.ok(result.access_token);
  return {
    key: result.access_token,
    client_id,
    refresh_token: result.refresh_token,
    expires: Date.now() / 1000 + 3601,
  };
}
const first = await issue("one"),
  second = await issue("two");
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
  assert.equal(list.length, 26);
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
  let tick = Date.parse("2025-03-18T14:00:10Z");
  t.mock.method(Date, "now", () => tick);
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
  tick = Date.parse("2025-03-18T14:11:10Z");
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
  for (const path of [
    "/api/world",
    "/api/world/reported_imports",
    "/api/industry",
    "/hk-cars.mjs",
  ])
    assert.equal((await send(path)).status, 401);
  assert.equal(
    (await register("https://untrusted.example/callback")).status,
    400,
  );
  assert.equal((await send("/api/keys")).status, 404);
  assert.equal(
    (await call("tools/list", {}, null, auth("tl_" + "0".repeat(64)))).status,
    401,
  );
});
test("rotate, revoke, expire and reject existing sessions", async (t) => {
  const third = await issue("three");
  const params = {
    client_id: third.client_id,
    grant_type: "refresh_token",
    refresh_token: third.refresh_token,
    resource,
  };
  const renewed = await (await send("/oauth/token", params)).json();
  assert.ok(renewed.access_token);
  assert.equal((await send("/oauth/token", params)).status, 400);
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
  assert.equal((await send("/oauth/disconnect", {}, "three")).status, 200);
  assert.equal((await call("tools/list", {}, sid, headers)).status, 401);
  assert.equal((await call("tools/list", {}, null, headers)).status, 401);
  t.mock.method(Date, "now", () => first.expires * 1000);
  assert.equal((await call("tools/list")).status, 401);
});

function chartFixture(url, skip = false) {
  const symbol = new URL(url).pathname.split("/").pop();
  const timestamp = [],
    close = [],
    volume = [];
  for (let i = 0; i < 62; i++) {
    if (skip && i === 36) continue;
    timestamp.push(Date.UTC(2026, 1, 1 + i, 17) / 1000);
    close.push(symbol === "AAA" ? 100 + i : symbol === "BBB" ? 100 - i : 100);
    volume.push(i >= 56 ? 200 : 100);
  }
  return Response.json({
    chart: {
      result: [
        {
          meta: { symbol, currency: "USD" },
          timestamp,
          indicators: {
            quote: [{ open: close, close, high: close, low: close, volume }],
          },
        },
      ],
    },
  });
}
test("completed closes, formulas, optional benchmark and tie ranks", async (t) => {
  t.mock.method(Date, "now", () => Date.UTC(2026, 1, 62, 18));
  let reads = 0;
  t.mock.method(globalThis, "fetch", async (url) => {
    reads++;
    return chartFixture(url);
  });
  const query = async (name, a) => (await tool(name, a)).structuredContent;
  const x = await query("factor_profile", { code: "AAA", benchmark: "BBB" });
  assert.equal(x.data.observations, 61);
  assert.equal(x.data.through, "2026-04-02");
  const [a, b] = x.data.rows;
  assert.equal(a.return_60d_pct, 60);
  assert.equal(a.return_20d_pct, 14.2857);
  assert.equal(a.volume_ratio_5_20, 2);
  assert.equal(a.max_drawdown_60d_pct, 0);
  assert.equal(b.max_drawdown_60d_pct, -60);
  assert.ok(a.volatility_20d_pct > 0);
  assert.equal(x.data.excess_20d_pp, 47.619);
  assert.equal(reads, 2);
  const params = { snapshot_id: x.snapshot_id };
  const replay = await query("verify_research", params);
  assert.equal(replay.data.matched, true);
  assert.equal(reads, 2);
  const denied = await (
    await call(
      "tools/call",
      { name: "verify_research", arguments: params },
      null,
      auth(second.key),
    )
  ).json();
  assert.equal(denied.result.structuredContent.status, "unavailable");
  const rank = await query("factor_screen", {
    codes: ["AAA", "BBB", "CCC", "DDD"],
    metric: "volatility_20d_pct",
  });
  assert.deepEqual(
    rank.data.rows.map((x) => x.rank),
    [1, 1, 3, 4],
  );
  assert.equal(rank.data.rows[0].code, "US.CCC");
  assert.equal(
    (await query("factor_profile", { code: "AAA", benchmark: "CCC" })).data
      .beta_60d,
    null,
  );
});
test("never rank mixed markets, mismatched dates, aliased duplicates or malformed baskets", async (t) => {
  t.mock.method(Date, "now", () => Date.UTC(2026, 1, 62, 18));
  let attempts = 0;
  t.mock.method(globalThis, "fetch", async (url) => {
    attempts++;
    return url.includes("yahoo")
      ? chartFixture(url, url.includes("BBB"))
      : new Response("denied", { status: 403 });
  });
  for (const codes of [
    [],
    ["AAA"],
    ["AAA", 1],
    Array(7).fill("QQQ"),
    "QQQ,SPY",
  ])
    assert.ok((await tool("factor_screen", { codes })).isError);
  for (const codes of [
    ["NVDA", "US.NVDA"],
    ["NVDA", "HK.00700"],
  ])
    assert.equal(
      (await tool("factor_screen", { codes })).structuredContent.data,
      null,
    );
  assert.equal(attempts, 0);
  assert.equal(
    (await tool("factor_screen", { codes: ["AAA", "BBB"] })).structuredContent
      .data,
    null,
  );
});
test("real calendar weeks, missing vs zero, entity validation and frozen alt signals", async (t) => {
  const ts = Date.UTC(2026, 6, 1, 14);
  t.mock.method(Date, "now", () => ts);
  const days = Array.from({ length: 28 }, (_, i) =>
    new Date(ts - (29 - i) * 86400000).toISOString().slice(0, 10),
  );
  let omit = false;
  t.mock.method(globalThis, "fetch", async (url) => {
    if (url.includes("wikimedia"))
      return Response.json({
        items: days.slice(0, omit ? -1 : 28).map((d, i) => ({
          project: "en.wikipedia",
          article: "Tencent",
          granularity: "daily",
          agent: "user",
          access: "all-access",
          timestamp: d.replaceAll("-", "") + "00",
          views: i >= 21 ? 30 : 20,
        })),
      });
    return Response.json({
      package: "react",
      downloads: days.map((d) => ({ day: d, downloads: 0 })),
    });
  });
  const q = async () =>
    (await tool("attention_trend", { code: "HK.00700" })).structuredContent;
  const a = await q();
  assert.equal(a.data.last_7d, 210);
  assert.equal(a.data.change_pct, 50);
  omit = true;
  assert.equal((await q()).data.last_7d, null);
  assert.equal(
    (await tool("verify_research", { snapshot_id: a.snapshot_id }))
      .structuredContent.data.matched,
    true,
  );
  assert.equal(
    (await tool("developer_activity", { package: "react" })).structuredContent
      .data.change_pct,
    null,
  );
  assert.equal(
    (await tool("developer_activity", { package: "other" })).structuredContent
      .data,
    null,
  );
  assert.ok((await tool("developer_activity", { package: "../file" })).isError);
  assert.equal(
    (await tool("attention_trend", { code: "QQQ" })).structuredContent.data,
    null,
  );
});
test("financing uses the security and market, with CNY and share columns separated", async (t) => {
  t.mock.method(Date, "now", () => Date.UTC(2026, 1, 10, 0));
  t.mock.method(globalThis, "fetch", async () =>
    Response.json({
      result: {
        data: Array.from({ length: 6 }, (_, i) => ({
          DATE: "2026-02-0" + (9 - i),
          SCODE: "600519",
          MARKET: "融资融券_沪证",
          RZYE: 150 - 10 * i,
          RZMRE: 25,
          RZCHE: 15,
          RQYE: 42,
          RQMCL: 7,
        })),
      },
    }),
  );
  const x = (await tool("margin_activity", { code: "600519" }))
    .structuredContent;
  assert.equal(x.data.net_5d, 50);
  assert.equal(x.data.balance_change_5d_pct, 50);
  assert.equal(x.data.rows.at(-1)[6], 7);
  assert.equal(
    (await tool("margin_activity", { code: "SZ.300750" })).structuredContent
      .data,
    null,
  );
});
test("browser lab is signed in, same-origin and limited to research", async () => {
  const lab = async (name, extra = {}) =>
    api.fetch(
      new Request("https://example.org/api/lab", {
        method: "POST",
        headers: {
          "content-type": "application/json",
          origin: "https://example.org",
          "MCP-Protocol-Version": v,
          "Mcp-Method": "tools/call",
          "Mcp-Name": name,
          "x-tickerlight-action": "research",
          ...extra,
        },
        body: JSON.stringify({
          id: 1,
          jsonrpc: "2.0",
          method: "tools/call",
          params: {
            name,
            arguments: { code: "QQQ" },
            _meta: { "io.modelcontextprotocol/protocolVersion": v },
          },
        }),
      }),
      { DB },
    );
  const signed = {
    "oai-authenticated-user-id": "tester",
    "oai-authenticated-user-email": "tester@example.invalid",
  };
  assert.equal((await lab("attention_trend")).status, 401);
  assert.equal(
    (
      await lab("attention_trend", {
        ...signed,
        origin: "https://elsewhere.example",
      })
    ).status,
    403,
  );
  assert.equal((await lab("market_snapshot", signed)).status, 400);
  assert.equal((await lab("attention_trend", signed)).status, 200);
});

import { parseCSV, describe } from "./local-data.mjs";
import { readFileSync } from "node:fs";
const defs = JSON.parse(
  readFileSync(new URL("./crosswalk.json", import.meta.url)),
);
test("daily export schemas preserve leading zeros, skip labels, refuse duplicates and invalid dates", () => {
  const rows = parseCSV(
    '\uFEFFStkcd,Trddt,Clsprc,Note\r\n证券代码,交易日期,收盘价,备注\r\n"000001",2025-01-06,99,"a,b"\r\n000001,20250102,100,"multi\nline"\r\n000001,20250103,110,x\n000001,20250230,86,x\n000002,20250103,11,z',
    defs,
  );
  assert.equal(rows.skipped, 2);
  assert.equal(rows.rows.size, 2);
  const view = describe(rows, "000001", "2025-01-02", "2025-01-06");
  assert.equal(view.max_drawdown_pct, -10);
  assert.equal(view.price_change_pct, -1);
  assert.equal(view.code, "000001");
  assert.throws(() => describe(rows, "000002", "2025-01-01", "2025-01-10"));
  const file = "Stkcd,Date,Clpr,Dret\n600519,2024/01/02,32,0.002";
  assert.equal(parseCSV(file, defs).source, "RESSET");
  assert.throws(() => parseCSV(file + "\n600519,20240102,33,0.003", defs));
  assert.throws(() => parseCSV("Stkcd,Date,Clpr\n600519,2024-02-30,NaN", defs));
  assert.throws(() => parseCSV('Stkcd,Date,Clpr\n"600519,2024-01-02,7', defs));
});
test("isolated private page, metadata only, no file or vendor query parameters", async (t) => {
  t.mock.method(globalThis, "fetch", () =>
    assert.fail("No network in schema tool"),
  );
  const page = await api.fetch(new Request("https://example.org/private"), {
    DB,
  });
  assert.match(
    page.headers.get("content-security-policy"),
    /connect-src 'none'/,
  );
  const guide = (await tool("research_schema", { dataset: "CSMAR" }))
    .structuredContent;
  assert.equal(guide.data.subscription_rows, false);
  assert.equal(guide.data.required.close, "Clsprc");
  assert.equal(
    (await tool("research_schema", { dataset: "RESSET" })).structuredContent
      .data.required.close,
    "Clpr",
  );
  assert.equal(
    (await tool("research_schema", { dataset: "RESSET", file: "sample.csv" }))
      .isError,
    true,
  );
});
test("drawdown uses the latest peak and first observed recovery in the selection", () => {
  const rows = parseCSV(
    "Stkcd,Date,Clpr\n000001,20240101,100\n000001,20240102,100\n000001,20240103,80\n000001,20240110,99\n000001,20240111,101",
    defs,
  );
  const study = (until) => describe(rows, "000001", "2024-01-01", until);
  assert.equal(study("2024-01-02").drawdown_episode, null);
  assert.deepEqual(study("2024-01-10").drawdown_episode, {
    peak: "2024-01-02",
    trough: "2024-01-03",
    recovered_on: null,
    calendar_days_from_peak: 8,
  });
  const all = study("2024-01-11");
  assert.equal(all.gaps_over_5_calendar_days, 1);
  assert.equal(all.drawdown_episode.recovered_on, "2024-01-11");
  assert.equal(all.drawdown_episode.calendar_days_from_peak, 9);
  assert.throws(() => parseCSV("Stkcd,Date,Clpr\n600519,2024-02/01,5", defs));
});
test("Hong Kong first registrations use a matching denominator, fixed months and replay", async (t) => {
  t.mock.method(globalThis, "fetch", () =>
    assert.fail("Use the official frozen edition"),
  );
  const src = JSON.parse(
    readFileSync(new URL("./hk-cars.json", import.meta.url)),
  );
  const rows = Object.values(src.series);
  assert.equal(rows.length, 25);
  for (const item of rows)
    for (const idx of [0, 1])
      assert.equal(
        Object.entries(item).reduce(
          (n, [k, v]) => n + (k === "ALL" ? 0 : v[idx]),
          0,
        ),
        item.ALL[idx],
      );
  const name = "hk_car_registrations";
  for (const [idx, fuel] of [
    [1, "electric"],
    [0, "all"],
  ]) {
    const x = (await tool(name, { make: "byd", fuel })).structuredContent;
    const last = x.data.months.at(-1);
    assert.equal(x.data.months.length, 13);
    assert.equal(last.registrations, rows.at(-1).BYD[idx]);
    assert.equal(last.market, rows.at(-1).ALL[idx]);
    assert.equal(last.previous_year, rows.at(-13).BYD[idx]);
    assert.ok(
      Math.abs(last.share_pct - (100 * last.registrations) / last.market) <
        0.0001,
    );
    assert.equal(
      (await tool("verify_research", { snapshot_id: x.snapshot_id }))
        .structuredContent.data.matched,
      true,
    );
  }
  assert.equal(
    (await tool(name, { make: "unknown" })).structuredContent.status,
    "unavailable",
  );
  assert.equal((await tool(name, { make: "BYD", fuel: "gas" })).isError, true);
  assert.equal(
    (await tool(name, { make: "ALL" })).structuredContent.data.months.at(-1)
      .share_pct,
    100,
  );
  const page = await api.fetch(
    new Request("https://example.org/auto", { headers: logged }),
    { DB },
  );
  assert.equal(page.status, 200);
  const module = await api.fetch(
    new Request("https://example.org/hk-cars.mjs", { headers: logged }),
    { DB },
  );
  assert.match(await module.text(), /DATA.GOV.HK/);
});
const release = JSON.parse(
  readFileSync(new URL("./industry.json", import.meta.url)),
);
const dashboard = async (db) =>
  (
    await api.fetch(
      new Request("https://example.org/api/industry", { headers: logged }),
      { DB: db },
    )
  ).json();
test("official monthly inputs agree across web, authenticated tool, aligned calendar and replay", async (t) => {
  let calls = 0;
  t.mock.method(globalThis, "fetch", async (url) => {
    calls++;
    assert.match(url, /industry-data\/monthly.json$/);
    return Response.json(release);
  });
  const web = await dashboard(DB);
  assert.equal(web.length, 4);
  const common = web.map((v) => v.reports[0].through).sort()[0];
  for (const v of web) {
    const first = v.reports[0];
    assert.equal(first.delivery, "scheduled");
    const q = (await tool(v.name, { months: 24 })).structuredContent;
    assert.deepEqual(q.data, first);
    const short = (await tool(v.name, { through: common, months: 6 }))
      .structuredContent;
    assert.equal(short.data.months.length, 6);
    assert.equal(short.data.months.at(-1).month, common);
    assert.equal(
      (await tool("verify_research", { snapshot_id: short.snapshot_id }))
        .structuredContent.data.matched,
      true,
    );
  }
  const memoryChip = (
    await tool("jp_semiconductor_shipments", { metric: "memory", months: 1 })
  ).structuredContent.data.months[0];
  assert.equal(
    memoryChip.value,
    memoryChip.components.sales + memoryChip.components.other_shipments,
  );
  const balance = (
    await tool("hk_merchandise_trade", { metric: "balance" })
  ).structuredContent.data.months.at(-1);
  assert.equal(balance.yoy_pct, null);
  assert.equal(balance.mom_pct, null);
  assert.equal(balance.yoy_change, balance.value - balance.previous_year);
  assert.equal(
    (await tool("hk_container_throughput", { months: 25 })).isError,
    true,
  );
  assert.equal(
    (await tool("jp_semiconductor_shipments", { through: "2026-13" })).isError,
    true,
  );
  assert.equal(
    (await tool("hk_electricity_consumption", { metric: "gas" })).isError,
    true,
  );
  assert.equal(
    (await tool("hk_merchandise_trade", { through: "2000-01" }))
      .structuredContent.status,
    "unavailable",
  );
  assert.equal(calls, 1);
});
test("reject bad totals, months, stale snapshots and upstream failures independently", async (t) => {
  const broken = structuredClone(release);
  const dates = Object.keys(broken.port.rows);
  delete broken.port.rows[dates[2]];
  Object.values(broken.power.rows)[0].total += 777;
  broken.chips.retained = true;
  t.mock.method(globalThis, "fetch", async () => Response.json(broken));
  const items = await dashboard(memory());
  assert.deepEqual(
    items.map((i) => i.reports[0].delivery),
    ["scheduled", "bundled", "bundled", "retained"],
  );
  const db = memory();
  const complete = structuredClone(release);
  Object.values(complete.trade.rows).at(-1).total += 1;
  t.mock.restoreAll();
  t.mock.method(globalThis, "fetch", async () => Response.json(complete));
  const newer = await dashboard(db);
  await db
    .prepare("UPDATE cache SET payload=json_set(payload,'$.retry',0)")
    .run();
  t.mock.restoreAll();
  t.mock.method(globalThis, "fetch", async () => {
    throw Error("offline");
  });
  const frozen = await dashboard(db);
  assert.equal(frozen[0].reports[0].delivery, "cached");
  assert.deepEqual(frozen[0].reports[0].months, newer[0].reports[0].months);
  assert.ok(frozen[0].warnings.length);
});

import { alignWorld } from "./alignment.mjs";
const worldFixture = JSON.parse(
  readFileSync(new URL("./world-seed.json", import.meta.url)),
);
const worldQuery = (k, db) =>
  api.fetch(
    new Request("https://example.org/api/world" + k, { headers: logged }),
    { DB: db },
  );
test("world catalog and all bundled series can be read without network", async (t) => {
  const db = memory();
  t.mock.method(globalThis, "fetch", async () => {
    throw Error("offline");
  });
  const items = await (await worldQuery("", db)).json();
  assert.equal(items.metrics.length, 145);
  for (const m of items.metrics) {
    const page = await (await worldQuery("/" + m.metric, db)).json();
    assert.equal(page.delivery, "bundled");
    assert.deepEqual(page.rows, worldFixture[m.metric].rows);
    assert.ok(page.source_urls.length >= 1);
    assert.ok(
      Object.keys(page.rows).every(
        (c) => !!page.labels?.[c] || items.markets.includes(c),
      ),
    );
  }
  assert.equal((await worldQuery("/constructor", db)).status, 404);
  assert.equal((await worldQuery("/__proto__", db)).status, 404);
});
test("same periods, percent points, nulls and zero baselines", () => {
  const a = alignWorld(
    ["2023", "2024", "2025"],
    { CN: [1, 0, 4], KR: [3, 4, null] },
    ["CN", "KR"],
    null,
    2,
    "USD",
  );
  assert.deepEqual(a.change.CN, [-100, null]);
  assert.equal(a.latest_common, "2024");
  assert.deepEqual(a.values.KR, [4, null]);
  const b = alignWorld(
    ["2024-01", "2024-02", "2025-01"],
    { TW: [-2, 5, 1] },
    ["TW", "US"],
    null,
    1,
    "%",
  );
  assert.deepEqual(b.change.TW, [3]);
  assert.equal(b.change_unit, "pp");
  assert.equal(b.latest_common, null);
  assert.deepEqual(b.missing_markets, ["US"]);
});
test("cross-market MCP, direction, latest shared period, replay, missing and invalid markets", async (t) => {
  t.mock.method(globalThis, "fetch", async (url) => {
    const metric = url.split("/").at(-1).split(".")[0];
    assert.ok(Object.hasOwn(worldFixture, metric));
    return Response.json(worldFixture[metric]);
  });
  const catalog = (await tool("world_catalog", {})).structuredContent.data;
  assert.equal(catalog.metrics.length, 145);
  const q = (await tool("compare_markets", {})).structuredContent;
  assert.equal(q.data.delivery, "published");
  assert.equal(q.data.indicator.code, "8542");
  for (const c of ["CN", "US", "KR", "TW", "JP", "HK"])
    assert.equal(
      q.data.values[c].at(-1),
      worldFixture.hs8542_in.rows[c].at(-1),
    );
  assert.equal(
    (await tool("verify_research", { snapshot_id: q.snapshot_id }))
      .structuredContent.data.matched,
    true,
  );
  const d = (await tool("compare_markets", { metric: "demand" }))
    .structuredContent;
  assert.ok(d.data.missing_markets.includes("HK"));
  assert.equal(d.status, "partial");
  const ports = (await tool("compare_markets", { metric: "ports" }))
    .structuredContent.data;
  assert.ok(ports.latest_common);
  const chip = (
    await tool("compare_markets", {
      metric: "hs854232_out",
      markets: ["KR", "CN"],
      periods: 2,
    })
  ).structuredContent.data;
  assert.deepEqual(chip.values.KR, worldFixture.hs854232_out.rows.KR.slice(-2));
  for (const a of [
    { markets: ["CN", "CN"] },
    { markets: ["ZZ"] },
    { metric: "constructor" },
    { through: "2000" },
  ])
    assert.equal(
      (await tool("compare_markets", a)).structuredContent.status,
      "unavailable",
    );
  assert.ok((await tool("compare_markets", { markets: [] })).isError);
});
test("ignore invalid upstream data, preserve the last good edition", async (t) => {
  const db = memory(),
    seed = worldFixture.hs8542_in;
  let data = seed;
  t.mock.method(globalThis, "fetch", async () => Response.json(data));
  const read = async () => (await worldQuery("/hs8542_in", db)).json();
  assert.equal((await read()).delivery, "published");
  for (const bad of [
    { ...seed, metric: "ports" },
    { ...seed, periods: seed.periods.slice(1) },
    { ...seed, rows: {} },
  ]) {
    db.prepare("UPDATE cache SET payload=json_set(payload,'$.retry',0)").run();
    data = bad;
    const prior = await read();
    assert.equal(prior.delivery, "cached");
    assert.deepEqual(prior.rows, seed.rows);
  }
});
test("statistical search and citation fetch respect metrics and issuer identifiers", async (t) => {
  t.mock.method(globalThis, "fetch", async () => {
    throw Error("offline");
  });
  const hit = await tool("search", { query: "TSMC" });
  assert.equal(hit.content.length, 1);
  const id = JSON.parse(hit.content[0].text).results[0].id;
  assert.equal(id, "tw_sales.2330");
  const doc = await tool("fetch", { id });
  assert.deepEqual(JSON.parse(doc.content[0].text), doc.structuredContent);
  assert.equal(
    JSON.parse(doc.structuredContent.text).values["2330"].at(-1),
    worldFixture.tw_sales.rows["2330"].at(-1),
  );
  assert.equal((await tool("fetch", { id: "../not-allowed" })).isError, true);
  for (const [metric, markets] of [
    ["reported_exports", ["CN", "HK", "US", "JP", "KR", "TW"]],
    ["tw_sales", ["2330", "2454"]],
    ["us_inventory", ["ELECTRONICS", "MACHINERY"]],
    ["corn_stocks", ["US", "CN"]],
    ["price_oil", ["BRENT", "WTI"]],
  ]) {
    const a = (await tool("compare_markets", { metric, markets }))
      .structuredContent;
    assert.ok(a.data.latest_common);
    assert.equal(
      a.data.values[markets[0]].at(-1),
      worldFixture[metric].rows[markets[0]].at(-1),
    );
    assert.equal(
      (await tool("verify_research", { snapshot_id: a.snapshot_id }))
        .structuredContent.data.matched,
      true,
    );
  }
  assert.equal(
    (await tool("compare_markets", { metric: "price_oil", markets: ["CN"] }))
      .structuredContent.status,
    "unavailable",
  );
});
